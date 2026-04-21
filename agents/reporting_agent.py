import json
import re
from typing import List

import anthropic

from models.learning_plan import LearningPlan
from models.progress import DailyProgress


_SYSTEM_PROMPT = """You are an expert learning analytics specialist and corporate coach who evaluates
employee onboarding progress and provides actionable feedback.

Your analysis is always:
- Data-driven, based on actual quiz performance and activity completion
- Encouraging while being honest about areas needing improvement
- Specific and actionable — not generic praise or vague suggestions
- Forward-looking with concrete recommendations for the next learning day

You always respond with valid JSON only — no markdown, no preamble, no explanation outside the JSON structure."""


def _strip_json(text: str) -> str:
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    return text.strip()


def _progress_summary(progress_records: List[DailyProgress]) -> str:
    lines = ["Prior Day Performance:"]
    for p in progress_records[-5:]:  # last 5 days for context
        correct = sum(1 for a in p.quiz_answers if a.is_correct)
        total = len(p.quiz_answers)
        lines.append(
            f"  Day {p.day}: Quiz {correct}/{total} ({p.quiz_score:.0f}%), "
            f"Readings: {len(p.completed_readings)}, "
            f"Scenario: {'Yes' if p.completed_scenario else 'No'}, "
            f"Time: {p.time_spent_minutes}min"
        )
    return "\n".join(lines)


class ReportingAgent:
    def __init__(self, client: anthropic.AnthropicVertex, model: str = "claude-opus-4-7@20250514"):
        self.client = client
        self.model = model

    def generate_report(
        self,
        learner_name: str,
        plan: LearningPlan,
        current_progress: DailyProgress,
        all_progress: List[DailyProgress],
    ) -> dict:
        system = [
            {
                "type": "text",
                "text": _SYSTEM_PROMPT,
                "cache_control": {"type": "ephemeral"},
            }
        ]

        day_plan = next((d for d in plan.days if d.day == current_progress.day), None)

        content_blocks = [
            {
                "type": "text",
                "text": (
                    f"## LEARNING PLAN CONTEXT\n\n"
                    f"Learner: {learner_name}\n"
                    f"Total Days: {plan.total_days}\n"
                    f"Overall Goals: {', '.join(plan.overall_goals)}\n\n"
                    f"{_progress_summary(all_progress)}"
                ),
                "cache_control": {"type": "ephemeral"},
            },
            {
                "type": "text",
                "text": self._build_report_prompt(learner_name, current_progress, day_plan),
            },
        ]

        response = self.client.messages.create(
            model=self.model,
            max_tokens=4000,
            thinking={"type": "adaptive"},
            system=system,
            messages=[{"role": "user", "content": content_blocks}],
            output_config={"effort": "high"},
        )

        text_content = ""
        for block in response.content:
            if block.type == "text":
                text_content += block.text

        raw = _strip_json(text_content)
        return json.loads(raw)

    def _build_report_prompt(
        self, learner_name: str, progress: DailyProgress, day_plan
    ) -> str:
        day_theme = day_plan.theme if day_plan else f"Day {progress.day}"
        objectives = day_plan.objectives if day_plan else []

        quiz_detail_lines = []
        for i, ans in enumerate(progress.quiz_answers, 1):
            status = "CORRECT" if ans.is_correct else "INCORRECT"
            quiz_detail_lines.append(
                f"  Q{i}: {ans.question_text[:80]}... → {ans.selected_option} [{status}]"
                + (f" (correct: {ans.correct_option})" if not ans.is_correct else "")
            )

        quiz_details = "\n".join(quiz_detail_lines) if quiz_detail_lines else "  No quiz taken."

        prior = [p for p in [] if p.day < progress.day]  # placeholder for trend

        return f"""Generate a progress report for Day {progress.day} for {learner_name}.

TODAY'S PERFORMANCE:
- Day Theme: {day_theme}
- Day Objectives: {', '.join(objectives)}
- Readings Completed: {len(progress.completed_readings)} ({', '.join(progress.completed_readings) or 'none'})
- Customer Scenario Completed: {'Yes' if progress.completed_scenario else 'No'}
- Quiz Score: {progress.quiz_score:.1f}% ({sum(1 for a in progress.quiz_answers if a.is_correct)}/{len(progress.quiz_answers)} correct)
- Time Spent: {progress.time_spent_minutes} minutes
- Learner Notes: {progress.notes or 'None'}

QUIZ QUESTION BREAKDOWN:
{quiz_details}

Return a JSON object with this exact structure:
{{
  "day": {progress.day},
  "learner_name": "{learner_name}",
  "summary": "2-3 sentence narrative summary of today's performance",
  "highlights": ["Specific achievement 1", "Specific achievement 2"],
  "strengths_demonstrated": ["Strength shown today based on quiz/activity performance"],
  "areas_for_improvement": ["Specific topic or skill that needs more attention"],
  "quiz_analysis": {{
    "score": {progress.quiz_score:.1f},
    "strong_areas": ["Topics where answers were correct"],
    "weak_areas": ["Topics where answers were wrong — be specific from the quiz details"],
    "misconceptions": ["Any notable misunderstandings revealed by wrong answers"]
  }},
  "recommendations": ["Specific action for tomorrow", "Resource or practice suggestion"],
  "overall_score": <number 0-100 reflecting holistic performance today>,
  "readiness_for_next_day": <true or false>,
  "cumulative_progress": {{
    "days_completed": {progress.day},
    "average_quiz_score": <calculate from all progress records or use today's score if first day>,
    "engagement_level": "high|medium|low based on time spent and completions",
    "on_track": <true or false>
  }}
}}"""
