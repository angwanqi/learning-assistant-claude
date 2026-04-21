import os
import uuid
from typing import Optional, List

from anthropic import AnthropicVertex
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich import box

from models.learner import LearnerProfile
from models.learning_plan import LearningPlan
from models.progress import DailyProgress, QuizAnswer
from storage.store import LearnerStore
from agents.planning_agent import PlanningAgent
from agents.content_agent import ContentAgent
from agents.reporting_agent import ReportingAgent

console = Console()


_DEFAULT_MODEL = "claude-opus-4-7@20250514"


class LearningAssistant:
    def __init__(self):
        project_id = os.environ.get("ANTHROPIC_VERTEX_PROJECT_ID")
        region = os.environ.get("CLOUD_ML_REGION", "us-east5")
        model = os.environ.get("VERTEX_MODEL", _DEFAULT_MODEL)

        self.client = AnthropicVertex(project_id=project_id, region=region)
        self.store = LearnerStore()
        self.planning_agent = PlanningAgent(self.client, model=model)
        self.content_agent = ContentAgent(self.client, model=model)
        self.reporting_agent = ReportingAgent(self.client, model=model)

    # --- Learner Management ---

    def create_learner(
        self,
        name: str,
        email: str,
        job_title: str,
        department: str,
        start_date: str,
        resume_text: str,
        job_description: str,
        onboarding_docs: str = "",
        knowledge_base: str = "",
        learning_plan_days: int = 30,
    ) -> LearnerProfile:
        learner = LearnerProfile(
            learner_id=str(uuid.uuid4())[:8],
            name=name,
            email=email,
            job_title=job_title,
            department=department,
            start_date=start_date,
            resume_text=resume_text,
            job_description=job_description,
            onboarding_docs=onboarding_docs,
            knowledge_base=knowledge_base,
            learning_plan_days=learning_plan_days,
        )
        self.store.save_learner(learner)
        return learner

    def get_learner(self, learner_id: str) -> Optional[LearnerProfile]:
        return self.store.load_learner(learner_id)

    def list_learners(self) -> List[LearnerProfile]:
        return self.store.list_learners()

    # --- Learning Plan ---

    def create_learning_plan(self, learner: LearnerProfile, num_days: int) -> LearningPlan:
        with console.status("[bold green]Generating personalized learning plan...", spinner="dots"):
            plan = self.planning_agent.create_plan(learner, num_days)
        self.store.save_plan(plan)
        return plan

    def get_learning_plan(self, learner_id: str) -> Optional[LearningPlan]:
        return self.store.load_plan(learner_id)

    # --- Day Content ---

    def generate_day_content(self, learner: LearnerProfile, day: int) -> dict:
        plan = self.store.load_plan(learner.learner_id)
        if not plan:
            raise ValueError(f"No learning plan found for learner {learner.learner_id}")

        day_plan = next((d for d in plan.days if d.day == day), None)
        if not day_plan:
            raise ValueError(f"Day {day} not found in learning plan")

        with console.status(
            f"[bold green]Generating content for Day {day}: {day_plan.theme}...", spinner="dots"
        ):
            content = self.content_agent.generate_day_content(plan, day_plan, learner.name)

        self.store.save_content(learner.learner_id, day, content)
        return content

    def get_day_content(self, learner_id: str, day: int) -> Optional[dict]:
        content = self.store.load_content(learner_id, day)
        if content is None:
            learner = self.store.load_learner(learner_id)
            if learner:
                content = self.generate_day_content(learner, day)
        return content

    # --- Progress ---

    def record_progress(
        self,
        learner_id: str,
        day: int,
        completed_readings: List[str],
        completed_scenario: bool,
        quiz_answers: List[QuizAnswer],
        notes: str = "",
        time_spent_minutes: int = 0,
    ) -> DailyProgress:
        total = len(quiz_answers)
        correct = sum(1 for a in quiz_answers if a.is_correct)
        score = (correct / total * 100) if total > 0 else 0.0

        progress = DailyProgress(
            learner_id=learner_id,
            day=day,
            completed_readings=completed_readings,
            completed_scenario=completed_scenario,
            quiz_answers=quiz_answers,
            quiz_score=score,
            notes=notes,
            time_spent_minutes=time_spent_minutes,
        )
        self.store.save_progress(progress)
        return progress

    # --- Reports ---

    def generate_report(self, learner_id: str, day: int) -> dict:
        learner = self.store.load_learner(learner_id)
        if not learner:
            raise ValueError(f"Learner {learner_id} not found")

        plan = self.store.load_plan(learner_id)
        if not plan:
            raise ValueError(f"No learning plan found for learner {learner_id}")

        current_progress = self.store.load_progress(learner_id, day)
        if not current_progress:
            raise ValueError(f"No progress recorded for Day {day}")

        all_progress = self.store.load_all_progress(learner_id)

        with console.status("[bold green]Generating progress report...", spinner="dots"):
            report = self.reporting_agent.generate_report(
                learner.name, plan, current_progress, all_progress
            )

        self.store.save_report(learner_id, day, report)
        return report

    # --- Display Helpers ---

    def display_plan_summary(self, plan: LearningPlan) -> None:
        console.print()
        console.print(
            Panel(
                f"[bold cyan]{plan.learner_name}[/bold cyan] — {plan.total_days}-Day Onboarding Plan\n\n"
                f"[bold]Skill Gap Analysis:[/bold] {plan.skill_gap_analysis[:200]}...\n\n"
                f"[bold]Overall Goals:[/bold]\n"
                + "\n".join(f"  • {g}" for g in plan.overall_goals),
                title="[bold green]Learning Plan Created",
                border_style="green",
            )
        )

        table = Table(box=box.SIMPLE, show_header=True, header_style="bold magenta")
        table.add_column("Day", style="cyan", width=5)
        table.add_column("Theme", style="white")
        table.add_column("Key Topics", style="dim")
        table.add_column("Type", style="yellow", width=12)

        for d in plan.days[:10]:
            day_type = "[bold yellow]MILESTONE[/bold yellow]" if d.milestone else "Regular"
            topics_preview = ", ".join(d.topics[:2])
            if len(d.topics) > 2:
                topics_preview += f" +{len(d.topics)-2} more"
            table.add_row(str(d.day), d.theme, topics_preview, day_type)

        if len(plan.days) > 10:
            table.add_row("...", f"({len(plan.days) - 10} more days)", "", "")

        console.print(table)

    def display_content_summary(self, content: dict, day: int) -> None:
        day_type = "MILESTONE DAY" if content.get("is_milestone") else f"Day {day}"
        readings = content.get("reading_materials", [])
        slides = content.get("slide_deck", {}).get("slides", [])
        scenario = content.get("customer_scenario", {})
        quiz = content.get("quiz", {}).get("questions", [])

        console.print(
            Panel(
                f"[bold cyan]{day_type}:[/bold cyan] {content.get('theme', '')}\n\n"
                f"[bold]Reading Materials:[/bold] {len(readings)} articles\n"
                + "\n".join(f"  • {r['title']}" for r in readings)
                + f"\n\n[bold]Slide Deck:[/bold] {len(slides)} slides — {content.get('slide_deck', {}).get('title', '')}\n\n"
                f"[bold]Customer Scenario:[/bold] {scenario.get('title', 'N/A')}\n\n"
                f"[bold]Quiz:[/bold] {len(quiz)} questions",
                title=f"[bold green]Content Ready",
                border_style="blue",
            )
        )

    def display_report(self, report: dict) -> None:
        score = report.get("overall_score", 0)
        score_color = "green" if score >= 80 else "yellow" if score >= 60 else "red"
        readiness = report.get("readiness_for_next_day", False)
        readiness_text = "[green]Ready[/green]" if readiness else "[yellow]Needs Review[/yellow]"

        highlights = "\n".join(f"  ✓ {h}" for h in report.get("highlights", []))
        improvements = "\n".join(
            f"  • {a}" for a in report.get("areas_for_improvement", [])
        )
        recommendations = "\n".join(
            f"  → {r}" for r in report.get("recommendations", [])
        )

        quiz_analysis = report.get("quiz_analysis", {})
        weak_areas = "\n".join(
            f"  ⚠ {w}" for w in quiz_analysis.get("weak_areas", [])
        )

        cumulative = report.get("cumulative_progress", {})

        body = (
            f"[bold]Summary:[/bold] {report.get('summary', '')}\n\n"
            f"[bold]Overall Score:[/bold] [{score_color}]{score}/100[/{score_color}]  |  "
            f"[bold]Readiness:[/bold] {readiness_text}\n\n"
        )

        if highlights:
            body += f"[bold green]Highlights:[/bold green]\n{highlights}\n\n"

        if weak_areas:
            body += f"[bold yellow]Areas Needing Attention:[/bold yellow]\n{weak_areas}\n\n"

        if improvements:
            body += f"[bold]Improvements:[/bold]\n{improvements}\n\n"

        if recommendations:
            body += f"[bold cyan]Recommendations:[/bold cyan]\n{recommendations}\n\n"

        body += (
            f"[bold]Cumulative:[/bold] {cumulative.get('days_completed', 0)} days completed  |  "
            f"Avg Quiz: {cumulative.get('average_quiz_score', score):.0f}%  |  "
            f"Engagement: {cumulative.get('engagement_level', 'N/A')}  |  "
            f"On Track: {'[green]Yes[/green]' if cumulative.get('on_track') else '[red]No[/red]'}"
        )

        console.print(
            Panel(
                body,
                title=f"[bold green]Day {report.get('day')} Progress Report — {report.get('learner_name')}",
                border_style="green",
            )
        )
