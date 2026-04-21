import json
import os
from pathlib import Path
from typing import List, Optional

from models.learner import LearnerProfile
from models.learning_plan import LearningPlan
from models.progress import DailyProgress


DATA_DIR = Path("data")


class LearnerStore:
    def __init__(self):
        self._dirs = {
            "learners": DATA_DIR / "learners",
            "plans": DATA_DIR / "plans",
            "content": DATA_DIR / "content",
            "progress": DATA_DIR / "progress",
            "reports": DATA_DIR / "reports",
        }
        for d in self._dirs.values():
            d.mkdir(parents=True, exist_ok=True)

    # --- Learner ---

    def save_learner(self, learner: LearnerProfile) -> None:
        path = self._dirs["learners"] / f"{learner.learner_id}.json"
        path.write_text(json.dumps(learner.to_dict(), indent=2))

    def load_learner(self, learner_id: str) -> Optional[LearnerProfile]:
        path = self._dirs["learners"] / f"{learner_id}.json"
        if not path.exists():
            return None
        return LearnerProfile.from_dict(json.loads(path.read_text()))

    def list_learners(self) -> List[LearnerProfile]:
        learners = []
        for f in self._dirs["learners"].glob("*.json"):
            try:
                learners.append(LearnerProfile.from_dict(json.loads(f.read_text())))
            except Exception:
                pass
        return sorted(learners, key=lambda l: l.created_at)

    # --- Learning Plan ---

    def save_plan(self, plan: LearningPlan) -> None:
        path = self._dirs["plans"] / f"{plan.learner_id}.json"
        path.write_text(json.dumps(plan.to_dict(), indent=2))

    def load_plan(self, learner_id: str) -> Optional[LearningPlan]:
        path = self._dirs["plans"] / f"{learner_id}.json"
        if not path.exists():
            return None
        return LearningPlan.from_dict(json.loads(path.read_text()))

    # --- Daily Content ---

    def save_content(self, learner_id: str, day: int, content: dict) -> None:
        path = self._dirs["content"] / f"{learner_id}_day{day:02d}.json"
        path.write_text(json.dumps(content, indent=2))

    def load_content(self, learner_id: str, day: int) -> Optional[dict]:
        path = self._dirs["content"] / f"{learner_id}_day{day:02d}.json"
        if not path.exists():
            return None
        return json.loads(path.read_text())

    # --- Progress ---

    def save_progress(self, progress: DailyProgress) -> None:
        path = self._dirs["progress"] / f"{progress.learner_id}_day{progress.day:02d}.json"
        path.write_text(json.dumps(progress.to_dict(), indent=2))

    def load_progress(self, learner_id: str, day: int) -> Optional[DailyProgress]:
        path = self._dirs["progress"] / f"{learner_id}_day{day:02d}.json"
        if not path.exists():
            return None
        return DailyProgress.from_dict(json.loads(path.read_text()))

    def load_all_progress(self, learner_id: str) -> List[DailyProgress]:
        records = []
        for f in sorted(self._dirs["progress"].glob(f"{learner_id}_day*.json")):
            try:
                records.append(DailyProgress.from_dict(json.loads(f.read_text())))
            except Exception:
                pass
        return records

    # --- Reports ---

    def save_report(self, learner_id: str, day: int, report: dict) -> None:
        path = self._dirs["reports"] / f"{learner_id}_day{day:02d}.json"
        path.write_text(json.dumps(report, indent=2))

    def load_report(self, learner_id: str, day: int) -> Optional[dict]:
        path = self._dirs["reports"] / f"{learner_id}_day{day:02d}.json"
        if not path.exists():
            return None
        return json.loads(path.read_text())
