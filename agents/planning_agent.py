import json
import re
from typing import Optional

import anthropic

from models.learner import LearnerProfile
from models.learning_plan import DayPlan, LearningPlan


_SYSTEM_PROMPT = """You are an expert corporate learning and development specialist with deep expertise in:
- Designing personalized employee onboarding programs
- Analyzing skill gaps between a candidate's background and role requirements
- Creating structured, progressive learning curricula
- Adult learning theory and competency-based development

Your role is to analyze learner documents and create highly customized, day-by-day learning plans that:
1. Acknowledge and build upon the learner's existing knowledge and experience
2. Progressively fill skill gaps identified from the job description
3. Are realistic and achievable within the specified timeframe
4. Include milestone checkpoints every 5 days for review and consolidation

You always respond with valid JSON only — no markdown, no preamble, no explanation outside the JSON structure."""


def _strip_json(text: str) -> str:
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    return text.strip()


class PlanningAgent:
    def __init__(self, client: anthropic.AnthropicVertex, model: str = "claude-opus-4-7@20250514"):
        self.client = client
        self.model = model

    def create_plan(self, learner: LearnerProfile, num_days: int) -> LearningPlan:
        system = [
            {
                "type": "text",
                "text": _SYSTEM_PROMPT,
                "cache_control": {"type": "ephemeral"},
            }
        ]

        doc_blocks = [
            {
                "type": "text",
                "text": f"## LEARNER RESUME\n\n{learner.resume_text}",
                "cache_control": {"type": "ephemeral"},
            },
            {
                "type": "text",
                "text": f"## JOB DESCRIPTION\n\n{learner.job_description}",
                "cache_control": {"type": "ephemeral"},
            },
        ]

        if learner.onboarding_docs.strip():
            doc_blocks.append(
                {
                    "type": "text",
                    "text": f"## COMPANY ONBOARDING DOCUMENTATION\n\n{learner.onboarding_docs}",
                    "cache_control": {"type": "ephemeral"},
                }
            )

        if learner.knowledge_base.strip():
            doc_blocks.append(
                {
                    "type": "text",
                    "text": f"## COMPANY KNOWLEDGE BASE\n\n{learner.knowledge_base}",
                    "cache_control": {"type": "ephemeral"},
                }
            )

        doc_blocks.append(
            {
                "type": "text",
                "text": self._build_planning_prompt(learner.name, learner.job_title, num_days),
            }
        )

        response = self.client.messages.create(
            model=self.model,
            max_tokens=8000,
            thinking={"type": "adaptive"},
            system=system,
            messages=[{"role": "user", "content": doc_blocks}],
            output_config={"effort": "high"},
        )

        usage = response.usage
        if hasattr(usage, "cache_read_input_tokens") and usage.cache_read_input_tokens:
            print(
                f"  [Cache] read={usage.cache_read_input_tokens} "
                f"created={getattr(usage, 'cache_creation_input_tokens', 0)}"
            )

        text_content = ""
        for block in response.content:
            if block.type == "text":
                text_content += block.text

        raw = _strip_json(text_content)
        data = json.loads(raw)

        days = []
        for d in data.get("days", []):
            days.append(
                DayPlan(
                    day=d["day"],
                    theme=d["theme"],
                    objectives=d.get("objectives", []),
                    key_skills=d.get("key_skills", []),
                    topics=d.get("topics", []),
                    suggested_resources=d.get("suggested_resources", []),
                    milestone=d.get("milestone", False),
                )
            )

        return LearningPlan(
            learner_id=learner.learner_id,
            learner_name=learner.name,
            total_days=num_days,
            overall_goals=data.get("overall_goals", []),
            skill_gap_analysis=data.get("skill_gap_analysis", ""),
            days=days,
        )

    def _build_planning_prompt(self, learner_name: str, job_title: str, num_days: int) -> str:
        milestone_days = list(range(5, num_days + 1, 5))
        milestone_note = f"Days {milestone_days} are milestone/checkpoint days." if milestone_days else ""

        return f"""Create a {num_days}-day personalized onboarding learning plan for {learner_name} who is joining as {job_title}.

{milestone_note}

Analyze the provided documents and return a JSON object with this exact structure:
{{
  "overall_goals": ["goal 1", "goal 2", ...],
  "skill_gap_analysis": "Detailed paragraph describing gaps between current skills and role requirements",
  "days": [
    {{
      "day": 1,
      "theme": "Day theme/focus area",
      "objectives": ["What the learner will be able to do after this day"],
      "key_skills": ["Skill 1", "Skill 2"],
      "topics": ["Topic 1", "Topic 2", "Topic 3"],
      "suggested_resources": ["Resource or activity 1", "Resource or activity 2"],
      "milestone": false
    }}
  ]
}}

Requirements:
- Every entry in "days" array must have day numbers 1 through {num_days} in order
- Milestone days (every 5th day) must have "milestone": true and focus on review/consolidation
- Early days should leverage the learner's existing strengths
- Progressively increase complexity and independence
- Topics must be specific and actionable, not generic
- Tailor content to {learner_name}'s actual background from the resume"""
