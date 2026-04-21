from dataclasses import dataclass, asdict, field
from typing import List, Optional


@dataclass
class DayPlan:
    day: int
    theme: str
    objectives: List[str]
    key_skills: List[str]
    topics: List[str]
    suggested_resources: List[str]
    milestone: bool = False

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "DayPlan":
        return cls(**data)


@dataclass
class LearningPlan:
    learner_id: str
    learner_name: str
    total_days: int
    overall_goals: List[str]
    skill_gap_analysis: str
    days: List[DayPlan] = field(default_factory=list)

    def to_dict(self) -> dict:
        d = asdict(self)
        return d

    @classmethod
    def from_dict(cls, data: dict) -> "LearningPlan":
        days = [DayPlan.from_dict(d) for d in data.get("days", [])]
        return cls(
            learner_id=data["learner_id"],
            learner_name=data["learner_name"],
            total_days=data["total_days"],
            overall_goals=data["overall_goals"],
            skill_gap_analysis=data["skill_gap_analysis"],
            days=days,
        )
