#!/usr/bin/env python3
"""Enterprise Learning Assistant — AI-powered employee onboarding platform."""

import os
import sys
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
from rich.console import Console
from rich.panel import Panel
from rich.prompt import Prompt, Confirm, IntPrompt
from rich.table import Table
from rich import box

load_dotenv()

console = Console()

SAMPLE_DOCS = Path("sample_docs")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _check_api_key() -> None:
    if not os.getenv("ANTHROPIC_VERTEX_PROJECT_ID"):
        console.print(
            Panel(
                "ANTHROPIC_VERTEX_PROJECT_ID is not set.\n\n"
                "Edit [bold].env[/bold] and set your Google Cloud project ID and region:\n"
                "  ANTHROPIC_VERTEX_PROJECT_ID=your-gcp-project-id\n"
                "  CLOUD_ML_REGION=us-east5\n\n"
                "You also need Google Cloud credentials (run [bold]gcloud auth application-default login[/bold])",
                title="[bold red]Missing Vertex AI Configuration",
                border_style="red",
            )
        )
        sys.exit(1)


def _get_document_input(label: str, sample_file: Optional[Path] = None) -> str:
    """Prompt user to provide a document via file path, paste, or skip."""
    console.print(f"\n[bold cyan]{label}[/bold cyan]")

    choices = ["1", "2", "3"]
    options = "[1] Enter file path  [2] Paste text  [3] Skip"

    if sample_file and sample_file.exists():
        choices.append("4")
        options += f"  [4] Use sample ({sample_file.name})"

    choice = Prompt.ask(options, choices=choices, default="3")

    if choice == "1":
        file_path = Prompt.ask("File path")
        path = Path(file_path.strip())
        if not path.exists():
            console.print(f"[red]File not found: {path}[/red]")
            return ""
        return path.read_text(encoding="utf-8").strip()

    elif choice == "2":
        console.print("Paste your text below. Enter [bold]---[/bold] on a new line when done:")
        lines = []
        while True:
            try:
                line = input()
            except EOFError:
                break
            if line.strip() == "---":
                break
            lines.append(line)
        return "\n".join(lines).strip()

    elif choice == "4" and sample_file and sample_file.exists():
        return sample_file.read_text(encoding="utf-8").strip()

    return ""


def _display_banner() -> None:
    console.print(
        Panel(
            "[bold cyan]Enterprise Learning Assistant[/bold cyan]\n"
            "[dim]AI-powered employee onboarding — built with Claude[/dim]",
            border_style="cyan",
            expand=False,
        )
    )


# ---------------------------------------------------------------------------
# Main Menu Actions
# ---------------------------------------------------------------------------

def _start_onboarding(assistant) -> None:
    """Collect learner information and generate a personalized learning plan."""
    console.print("\n[bold green]New Employee Onboarding[/bold green]\n")

    name = Prompt.ask("[bold]Full name[/bold]")
    email = Prompt.ask("[bold]Email address[/bold]")
    job_title = Prompt.ask("[bold]Job title[/bold]")
    department = Prompt.ask("[bold]Department[/bold]")
    start_date = Prompt.ask("[bold]Start date[/bold]", default="Today")

    # Number of days — always ask the user
    console.print()
    while True:
        num_days = IntPrompt.ask(
            "[bold]How many days should the learning plan cover?[/bold] (1–90)"
        )
        if 1 <= num_days <= 90:
            break
        console.print("[red]Please enter a number between 1 and 90.[/red]")

    console.print("\n[bold]Now let's load the relevant documents.[/bold]")

    resume_text = _get_document_input(
        "Resume / CV", SAMPLE_DOCS / "sample_resume.txt"
    )
    if not resume_text:
        console.print("[red]Resume is required. Aborting.[/red]")
        return

    job_description = _get_document_input(
        "Job Description", SAMPLE_DOCS / "sample_job_description.txt"
    )
    if not job_description:
        console.print("[red]Job description is required. Aborting.[/red]")
        return

    onboarding_docs = _get_document_input(
        "Company Onboarding Documentation (optional)",
        SAMPLE_DOCS / "sample_onboarding_guide.txt",
    )

    knowledge_base = _get_document_input(
        "Company Knowledge Base / Product Docs (optional)"
    )

    console.print()
    console.print(
        f"Creating profile for [bold cyan]{name}[/bold cyan] — "
        f"[bold]{num_days}-day[/bold] plan as [bold]{job_title}[/bold]..."
    )

    learner = assistant.create_learner(
        name=name,
        email=email,
        job_title=job_title,
        department=department,
        start_date=start_date,
        resume_text=resume_text,
        job_description=job_description,
        onboarding_docs=onboarding_docs,
        knowledge_base=knowledge_base,
        learning_plan_days=num_days,
    )

    console.print(f"[green]Learner profile created.[/green] ID: [bold]{learner.learner_id}[/bold]")

    plan = assistant.create_learning_plan(learner, num_days)
    assistant.display_plan_summary(plan)

    console.print(
        f"\n[green]✓ Learning plan saved.[/green] "
        f"Learner ID: [bold cyan]{learner.learner_id}[/bold cyan] — keep this to return to this session."
    )


def _generate_content(assistant) -> None:
    """Generate content for a specific learner and day."""
    console.print("\n[bold green]Generate Day Content[/bold green]\n")

    learner_id = Prompt.ask("Learner ID")
    learner = assistant.get_learner(learner_id)
    if not learner:
        console.print(f"[red]Learner {learner_id} not found.[/red]")
        return

    plan = assistant.get_learning_plan(learner_id)
    if not plan:
        console.print("[red]No learning plan found. Run onboarding first.[/red]")
        return

    day = IntPrompt.ask(f"Day number (1–{plan.total_days})")
    if not 1 <= day <= plan.total_days:
        console.print(f"[red]Day must be between 1 and {plan.total_days}.[/red]")
        return

    # Check if already generated
    existing = assistant.store.load_content(learner_id, day)
    if existing:
        if not Confirm.ask(f"Content for Day {day} already exists. Regenerate?"):
            assistant.display_content_summary(existing, day)
            return

    content = assistant.generate_day_content(learner, day)
    assistant.display_content_summary(content, day)


def _display_quiz(content: dict) -> list:
    """Display quiz questions and collect answers. Returns list of QuizAnswer."""
    from models.progress import QuizAnswer

    questions = content.get("quiz", {}).get("questions", [])
    if not questions:
        console.print("[yellow]No quiz questions found in content.[/yellow]")
        return []

    console.print(f"\n[bold cyan]Quiz — {len(questions)} questions[/bold cyan]\n")
    answers = []

    for q in questions:
        qnum = q.get("question_number", len(answers) + 1)
        console.print(f"[bold]Q{qnum}.[/bold] {q['question']}")
        options = q.get("options", {})
        for letter, text in options.items():
            console.print(f"  [cyan]{letter}[/cyan]. {text}")

        valid_choices = list(options.keys())
        selected = Prompt.ask("Your answer", choices=valid_choices).upper()
        correct = q.get("correct_answer", "").upper()
        is_correct = selected == correct

        if is_correct:
            console.print("[green]✓ Correct![/green]")
        else:
            console.print(f"[red]✗ Incorrect.[/red] Correct answer: [green]{correct}[/green]")
        console.print(f"[dim]{q.get('explanation', '')}[/dim]\n")

        answers.append(
            QuizAnswer(
                question_index=qnum - 1,
                question_text=q["question"],
                selected_option=selected,
                correct_option=correct,
                is_correct=is_correct,
                explanation=q.get("explanation", ""),
            )
        )

    correct_count = sum(1 for a in answers if a.is_correct)
    score = correct_count / len(answers) * 100
    score_color = "green" if score >= 80 else "yellow" if score >= 60 else "red"
    console.print(
        f"[bold]Quiz Score: [{score_color}]{correct_count}/{len(answers)} "
        f"({score:.0f}%)[/{score_color}][/bold]\n"
    )

    return answers


def _record_progress(assistant) -> None:
    """Interactively record a learner's daily progress."""
    console.print("\n[bold green]Record Daily Progress[/bold green]\n")

    learner_id = Prompt.ask("Learner ID")
    learner = assistant.get_learner(learner_id)
    if not learner:
        console.print(f"[red]Learner {learner_id} not found.[/red]")
        return

    plan = assistant.get_learning_plan(learner_id)
    if not plan:
        console.print("[red]No learning plan found.[/red]")
        return

    day = IntPrompt.ask(f"Day number (1–{plan.total_days})")
    if not 1 <= day <= plan.total_days:
        console.print(f"[red]Day must be between 1 and {plan.total_days}.[/red]")
        return

    content = assistant.store.load_content(learner_id, day)
    if not content:
        console.print(f"[yellow]No content found for Day {day}. Generating now...[/yellow]")
        content = assistant.generate_day_content(learner, day)

    # Readings
    readings = content.get("reading_materials", [])
    completed_readings = []
    if readings:
        console.print(f"\n[bold]Reading Materials ({len(readings)} items):[/bold]")
        for r in readings:
            console.print(f"\n[bold cyan]{r['title']}[/bold cyan]")
            console.print(r["content"][:600] + ("..." if len(r["content"]) > 600 else ""))
            console.print("\n[bold]Key Takeaways:[/bold]")
            for t in r.get("key_takeaways", []):
                console.print(f"  • {t}")
            if Confirm.ask(f"\nMark '{r['title']}' as completed?", default=True):
                completed_readings.append(r["title"])

    # Scenario
    scenario = content.get("customer_scenario", {})
    completed_scenario = False
    if scenario:
        console.print(f"\n[bold cyan]Customer Scenario: {scenario.get('title', '')}[/bold cyan]")
        console.print(f"\n[bold]Background:[/bold] {scenario.get('background', '')}")
        console.print(f"\n[bold]Challenge:[/bold] {scenario.get('challenge', '')}")
        console.print(f"\n[bold]Approach:[/bold] {scenario.get('approach', '')}")
        if scenario.get("common_pitfalls"):
            console.print("\n[bold yellow]Common Pitfalls:[/bold yellow]")
            for p in scenario["common_pitfalls"]:
                console.print(f"  ⚠ {p}")
        completed_scenario = Confirm.ask("\nMark scenario as completed?", default=True)

    # Quiz
    quiz_answers = []
    if content.get("quiz", {}).get("questions"):
        if Confirm.ask("\nTake the quiz now?", default=True):
            quiz_answers = _display_quiz(content)

    notes = Prompt.ask("\nAny notes or reflections for today?", default="")
    time_spent = IntPrompt.ask("Time spent today (minutes)", default=60)

    progress = assistant.record_progress(
        learner_id=learner_id,
        day=day,
        completed_readings=completed_readings,
        completed_scenario=completed_scenario,
        quiz_answers=quiz_answers,
        notes=notes,
        time_spent_minutes=time_spent,
    )

    console.print(f"\n[green]✓ Progress recorded for Day {day}.[/green]")

    if Confirm.ask("Generate progress report now?", default=True):
        report = assistant.generate_report(learner_id, day)
        assistant.display_report(report)


def _view_report(assistant) -> None:
    """View a previously generated or newly generated progress report."""
    console.print("\n[bold green]View Progress Report[/bold green]\n")

    learner_id = Prompt.ask("Learner ID")
    day = IntPrompt.ask("Day number")

    existing = assistant.store.load_report(learner_id, day)
    if existing:
        assistant.display_report(existing)
        return

    progress = assistant.store.load_progress(learner_id, day)
    if not progress:
        console.print(f"[red]No progress recorded for Day {day}. Record progress first.[/red]")
        return

    report = assistant.generate_report(learner_id, day)
    assistant.display_report(report)


def _list_learners(assistant) -> None:
    """Display all registered learners."""
    learners = assistant.list_learners()
    if not learners:
        console.print("[yellow]No learners registered yet.[/yellow]")
        return

    table = Table(title="Registered Learners", box=box.ROUNDED, show_header=True, header_style="bold magenta")
    table.add_column("ID", style="cyan", width=10)
    table.add_column("Name", style="white")
    table.add_column("Job Title", style="dim")
    table.add_column("Department", style="dim")
    table.add_column("Plan Days", justify="right", style="yellow")
    table.add_column("Start Date", style="dim")

    for l in learners:
        table.add_row(
            l.learner_id,
            l.name,
            l.job_title,
            l.department,
            str(l.learning_plan_days),
            l.start_date,
        )

    console.print(table)


def _view_day_content(assistant) -> None:
    """Display full day content for a learner."""
    console.print("\n[bold green]View Day Content[/bold green]\n")

    learner_id = Prompt.ask("Learner ID")
    day = IntPrompt.ask("Day number")

    content = assistant.store.load_content(learner_id, day)
    if not content:
        learner = assistant.get_learner(learner_id)
        if not learner:
            console.print(f"[red]Learner {learner_id} not found.[/red]")
            return
        console.print("[yellow]Content not yet generated. Generating now...[/yellow]")
        content = assistant.generate_day_content(learner, day)

    assistant.display_content_summary(content, day)

    if Confirm.ask("\nView full reading materials?", default=False):
        for r in content.get("reading_materials", []):
            console.print(
                Panel(r["content"], title=f"[cyan]{r['title']}[/cyan]", border_style="blue")
            )

    if Confirm.ask("\nView slide deck?", default=False):
        deck = content.get("slide_deck", {})
        console.print(f"\n[bold]Presentation:[/bold] {deck.get('title', '')}\n")
        for slide in deck.get("slides", []):
            console.print(f"[bold cyan]Slide {slide['slide_number']}: {slide['title']}[/bold cyan]")
            for b in slide.get("bullets", []):
                console.print(f"  • {b}")
            if slide.get("speaker_notes"):
                console.print(f"  [dim]Notes: {slide['speaker_notes']}[/dim]")
            console.print()


# ---------------------------------------------------------------------------
# Main Loop
# ---------------------------------------------------------------------------

def main() -> None:
    _check_api_key()
    _display_banner()

    from agents.learning_assistant import LearningAssistant
    assistant = LearningAssistant()

    menu_options = {
        "1": ("Start New Employee Onboarding", _start_onboarding),
        "2": ("Generate Day Content", _generate_content),
        "3": ("Record Daily Progress & Take Quiz", _record_progress),
        "4": ("View Progress Report", _view_report),
        "5": ("Browse Day Content", _view_day_content),
        "6": ("List All Learners", _list_learners),
        "0": ("Exit", None),
    }

    while True:
        console.print("\n[bold]Main Menu[/bold]")
        for key, (label, _) in menu_options.items():
            console.print(f"  [cyan]{key}[/cyan]. {label}")

        choice = Prompt.ask("\nChoose an option", choices=list(menu_options.keys()))

        if choice == "0":
            console.print("\n[dim]Goodbye![/dim]")
            break

        _, action = menu_options[choice]
        try:
            action(assistant)
        except KeyboardInterrupt:
            console.print("\n[yellow]Cancelled.[/yellow]")
        except Exception as e:
            console.print(f"\n[red]Error: {e}[/red]")


if __name__ == "__main__":
    main()
