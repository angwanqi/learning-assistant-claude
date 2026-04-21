from dataclasses import dataclass, asdict, field
from typing import List, Optional
from datetime import datetime


@dataclass
class QuizAnswer:
    question_index: int
    question_text: str
    selected_option: str
    correct_option: str
    is_correct: bool
    explanation: str

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "QuizAnswer":
        return cls(**data)


@dataclass
class DailyProgress:
    learner_id: str
    day: int
    completed_readings: List[str] = field(default_factory=list)
    completed_scenario: bool = False
    quiz_answers: List[QuizAnswer] = field(default_factory=list)
    quiz_score: float = 0.0
    notes: str = ""
    time_spent_minutes: int = 0
    recorded_at: str = field(default_factory=lambda: datetime.now().isoformat())

    def to_dict(self) -> dict:
        d = asdict(self)
        return d

    @classmethod
    def from_dict(cls, data: dict) -> "DailyProgress":
        answers = [QuizAnswer.from_dict(a) for a in data.get("quiz_answers", [])]
        return cls(
            learner_id=data["learner_id"],
            day=data["day"],
            completed_readings=data.get("completed_readings", []),
            completed_scenario=data.get("completed_scenario", False),
            quiz_answers=answers,
            quiz_score=data.get("quiz_score", 0.0),
            notes=data.get("notes", ""),
            time_spent_minutes=data.get("time_spent_minutes", 0),
            recorded_at=data.get("recorded_at", datetime.now().isoformat()),
        )
