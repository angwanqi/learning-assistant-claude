import json
import re

import anthropic

from models.learning_plan import DayPlan, LearningPlan


_SYSTEM_PROMPT = """You are an expert instructional designer and corporate trainer who creates engaging,
practical learning content for enterprise employee onboarding programs.

You specialize in:
- Writing clear, concise technical and business reading materials
- Designing impactful slide deck outlines
- Crafting realistic customer scenario role-play exercises
- Building fair, educational quiz questions that reinforce learning

Your content is always:
- Directly relevant to the learner's specific role and industry
- Grounded in real-world application, not just theory
- Progressive — building on prior days' content
- Engaging and appropriately challenging

You always respond with valid JSON only — no markdown, no preamble, no explanation outside the JSON structure."""


def _strip_json(text: str) -> str:
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    return text.strip()


def _plan_summary(plan: LearningPlan) -> str:
    lines = [
        f"Learner: {plan.learner_name}",
        f"Total Duration: {plan.total_days} days",
        "",
        "Overall Goals:",
        *[f"  - {g}" for g in plan.overall_goals],
        "",
        f"Skill Gap Analysis: {plan.skill_gap_analysis}",
        "",
        "Day-by-Day Overview:",
    ]
    for d in plan.days:
        milestone_tag = " [MILESTONE]" if d.milestone else ""
        lines.append(f"  Day {d.day}{milestone_tag}: {d.theme}")
        lines.append(f"    Topics: {', '.join(d.topics[:3])}")
    return "\n".join(lines)


class ContentAgent:
    def __init__(self, client: anthropic.AnthropicVertex, model: str = "claude-opus-4-7@20250514"):
        self.client = client
        self.model = model

    def generate_day_content(
        self, plan: LearningPlan, day_plan: DayPlan, learner_name: str
    ) -> dict:
        system = [
            {
                "type": "text",
                "text": _SYSTEM_PROMPT,
                "cache_control": {"type": "ephemeral"},
            }
        ]

        content_blocks = [
            {
                "type": "text",
                "text": f"## FULL LEARNING PLAN\n\n{_plan_summary(plan)}",
                "cache_control": {"type": "ephemeral"},
            },
            {
                "type": "text",
                "text": self._build_content_prompt(learner_name, day_plan),
            },
        ]

        full_text = ""
        with self.client.messages.stream(
            model=self.model,
            max_tokens=16000,
            thinking={"type": "adaptive"},
            system=system,
            messages=[{"role": "user", "content": content_blocks}],
            output_config={"effort": "high"},
        ) as stream:
            for text in stream.text_stream:
                full_text += text
            final = stream.get_final_message()

        usage = final.usage
        if hasattr(usage, "cache_read_input_tokens") and usage.cache_read_input_tokens:
            print(
                f"  [Cache] read={usage.cache_read_input_tokens} "
                f"created={getattr(usage, 'cache_creation_input_tokens', 0)}"
            )

        raw = _strip_json(full_text)
        return json.loads(raw)

    def _build_content_prompt(self, learner_name: str, day_plan: DayPlan) -> str:
        num_quiz_questions = 10 if day_plan.milestone else 5
        milestone_note = (
            "\n\nThis is a MILESTONE day — provide a comprehensive review that covers all topics "
            "from the preceding 5-day block. The quiz should be more thorough (10 questions)."
            if day_plan.milestone
            else ""
        )

        return f"""Generate complete learning content for Day {day_plan.day} for {learner_name}.{milestone_note}

Day Details:
- Theme: {day_plan.theme}
- Objectives: {', '.join(day_plan.objectives)}
- Key Skills: {', '.join(day_plan.key_skills)}
- Topics: {', '.join(day_plan.topics)}

Return a JSON object with this exact structure:
{{
  "day": {day_plan.day},
  "theme": "{day_plan.theme}",
  "is_milestone": {"true" if day_plan.milestone else "false"},
  "reading_materials": [
    {{
      "title": "Article/Document title",
      "content": "Full reading content (minimum 300 words). Write substantive, educational prose that teaches the topic thoroughly. Include examples, context, and practical insights.",
      "key_takeaways": ["Takeaway 1", "Takeaway 2", "Takeaway 3"]
    }}
  ],
  "slide_deck": {{
    "title": "Presentation title",
    "slides": [
      {{
        "slide_number": 1,
        "title": "Slide title",
        "bullets": ["Bullet point 1", "Bullet point 2"],
        "speaker_notes": "What the presenter would say for this slide"
      }}
    ]
  }},
  "customer_scenario": {{
    "title": "Scenario title",
    "background": "Detailed context about the customer situation (2-3 sentences)",
    "challenge": "The specific problem or request the learner must address",
    "approach": "Step-by-step guidance on how to handle this scenario",
    "common_pitfalls": ["Mistake to avoid 1", "Mistake to avoid 2"],
    "success_criteria": ["What a successful resolution looks like"]
  }},
  "quiz": {{
    "questions": [
      {{
        "question_number": 1,
        "question": "Clear question text",
        "options": {{
          "A": "Option A text",
          "B": "Option B text",
          "C": "Option C text",
          "D": "Option D text"
        }},
        "correct_answer": "A",
        "explanation": "Why this answer is correct and why others are wrong"
      }}
    ]
  }}
}}

Requirements:
- Provide exactly 2-3 reading materials, each at least 300 words of substantive content
- Slide deck should have 6-10 slides (first slide = title, last slide = key takeaways)
- Customer scenario must be realistic for {learner_name}'s role
- Quiz must have exactly {num_quiz_questions} multiple-choice questions (A/B/C/D)
- All content must directly address today's topics and objectives"""
