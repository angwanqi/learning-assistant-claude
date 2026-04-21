from dataclasses import dataclass, asdict, field
from typing import Optional
from datetime import datetime


@dataclass
class LearnerProfile:
    learner_id: str
    name: str
    email: str
    job_title: str
    department: str
    start_date: str
    resume_text: str
    job_description: str
    onboarding_docs: str
    knowledge_base: str
    learning_plan_days: int = 30
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "LearnerProfile":
        return cls(**data)
