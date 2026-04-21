"""Flask web UI for the Enterprise Learning Assistant."""

import os
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
from flask import (
    Flask,
    abort,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)

load_dotenv()

from agents.learning_assistant import LearningAssistant
from models.progress import QuizAnswer

SAMPLE_DOCS = Path("sample_docs")

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET", "dev-secret-change-me")

_assistant: Optional[LearningAssistant] = None


def get_assistant() -> LearningAssistant:
    global _assistant
    if _assistant is None:
        _assistant = LearningAssistant()
    return _assistant


def _require_vertex_config() -> Optional[str]:
    if not os.environ.get("ANTHROPIC_VERTEX_PROJECT_ID"):
        return (
            "ANTHROPIC_VERTEX_PROJECT_ID is not set. Edit .env and set your "
            "Google Cloud project ID, then run "
            "`gcloud auth application-default login`."
        )
    return None


def _read_document_field(field_name: str, sample_filename: str = "") -> str:
    """Resolve a document from the form: uploaded file > pasted text > sample."""
    upload = request.files.get(f"{field_name}_file")
    if upload and upload.filename:
        try:
            return upload.read().decode("utf-8").strip()
        except UnicodeDecodeError:
            return ""

    pasted = request.form.get(f"{field_name}_text", "").strip()
    if pasted:
        return pasted

    if request.form.get(f"{field_name}_use_sample") == "on" and sample_filename:
        sample_path = SAMPLE_DOCS / sample_filename
        if sample_path.exists():
            return sample_path.read_text(encoding="utf-8").strip()

    return ""


def _day_status(learner_id: str, day: int) -> dict:
    store = get_assistant().store
    return {
        "has_content": store.load_content(learner_id, day) is not None,
        "has_progress": store.load_progress(learner_id, day) is not None,
        "has_report": store.load_report(learner_id, day) is not None,
    }


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


@app.route("/")
def dashboard():
    config_error = _require_vertex_config()
    learners = []
    if not config_error:
        learners = get_assistant().list_learners()
    return render_template(
        "dashboard.html", learners=learners, config_error=config_error
    )


@app.route("/learners/new", methods=["GET", "POST"])
def new_learner():
    config_error = _require_vertex_config()
    if config_error:
        flash(config_error, "error")
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip()
        job_title = request.form.get("job_title", "").strip()
        department = request.form.get("department", "").strip()
        start_date = request.form.get("start_date", "").strip() or "Today"
        try:
            num_days = int(request.form.get("num_days", "30"))
        except ValueError:
            num_days = 30
        num_days = max(1, min(90, num_days))

        resume_text = _read_document_field("resume", "sample_resume.txt")
        job_description = _read_document_field(
            "job_description", "sample_job_description.txt"
        )
        onboarding_docs = _read_document_field(
            "onboarding_docs", "sample_onboarding_guide.txt"
        )
        knowledge_base = _read_document_field("knowledge_base", "")

        errors = []
        if not name:
            errors.append("Full name is required.")
        if not email:
            errors.append("Email is required.")
        if not job_title:
            errors.append("Job title is required.")
        if not department:
            errors.append("Department is required.")
        if not resume_text:
            errors.append("Resume is required (upload, paste, or use sample).")
        if not job_description:
            errors.append(
                "Job description is required (upload, paste, or use sample)."
            )

        if errors:
            for err in errors:
                flash(err, "error")
            return render_template("new_learner.html", form=request.form)

        assistant = get_assistant()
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
        assistant.create_learning_plan(learner, num_days)
        flash(
            f"Learner profile and {num_days}-day plan created. "
            f"Learner ID: {learner.learner_id}",
            "success",
        )
        return redirect(url_for("learner_detail", learner_id=learner.learner_id))

    return render_template("new_learner.html", form={})


@app.route("/learners/<learner_id>")
def learner_detail(learner_id: str):
    assistant = get_assistant()
    learner = assistant.get_learner(learner_id)
    if not learner:
        abort(404)
    plan = assistant.get_learning_plan(learner_id)
    day_states = []
    if plan:
        for day in plan.days:
            day_states.append({"day": day, "status": _day_status(learner_id, day.day)})
    return render_template(
        "learner_detail.html",
        learner=learner,
        plan=plan,
        day_states=day_states,
    )


@app.route("/learners/<learner_id>/day/<int:day>/generate", methods=["POST"])
def generate_day(learner_id: str, day: int):
    assistant = get_assistant()
    learner = assistant.get_learner(learner_id)
    if not learner:
        abort(404)
    try:
        assistant.generate_day_content(learner, day)
        flash(f"Day {day} content generated.", "success")
    except Exception as e:
        flash(f"Failed to generate content: {e}", "error")
    return redirect(url_for("day_content", learner_id=learner_id, day=day))


@app.route("/learners/<learner_id>/day/<int:day>")
def day_content(learner_id: str, day: int):
    assistant = get_assistant()
    learner = assistant.get_learner(learner_id)
    if not learner:
        abort(404)
    plan = assistant.get_learning_plan(learner_id)
    if not plan:
        flash("No learning plan yet.", "error")
        return redirect(url_for("learner_detail", learner_id=learner_id))

    content = assistant.store.load_content(learner_id, day)
    progress = assistant.store.load_progress(learner_id, day)
    report = assistant.store.load_report(learner_id, day)

    return render_template(
        "day_content.html",
        learner=learner,
        plan=plan,
        day=day,
        content=content,
        progress=progress,
        report=report,
    )


@app.route("/learners/<learner_id>/day/<int:day>/quiz", methods=["GET", "POST"])
def quiz(learner_id: str, day: int):
    assistant = get_assistant()
    learner = assistant.get_learner(learner_id)
    if not learner:
        abort(404)

    content = assistant.store.load_content(learner_id, day)
    if not content:
        flash("Generate day content first.", "error")
        return redirect(url_for("day_content", learner_id=learner_id, day=day))

    questions = content.get("quiz", {}).get("questions", [])
    readings = content.get("reading_materials", [])
    scenario = content.get("customer_scenario", {})

    if request.method == "POST":
        completed_readings = []
        for r in readings:
            field = f"reading_{r['title']}"
            if request.form.get(field) == "on":
                completed_readings.append(r["title"])

        completed_scenario = request.form.get("scenario_done") == "on"

        quiz_answers = []
        for q in questions:
            qnum = q.get("question_number", len(quiz_answers) + 1)
            selected = request.form.get(f"q_{qnum}", "").upper().strip()
            if not selected:
                continue
            correct = q.get("correct_answer", "").upper()
            quiz_answers.append(
                QuizAnswer(
                    question_index=qnum - 1,
                    question_text=q["question"],
                    selected_option=selected,
                    correct_option=correct,
                    is_correct=selected == correct,
                    explanation=q.get("explanation", ""),
                )
            )

        notes = request.form.get("notes", "").strip()
        try:
            time_spent = int(request.form.get("time_spent", "60"))
        except ValueError:
            time_spent = 60

        assistant.record_progress(
            learner_id=learner_id,
            day=day,
            completed_readings=completed_readings,
            completed_scenario=completed_scenario,
            quiz_answers=quiz_answers,
            notes=notes,
            time_spent_minutes=time_spent,
        )
        flash(f"Progress recorded for Day {day}.", "success")
        return redirect(
            url_for("generate_report", learner_id=learner_id, day=day)
        )

    return render_template(
        "quiz.html",
        learner=learner,
        day=day,
        content=content,
        questions=questions,
        readings=readings,
        scenario=scenario,
    )


@app.route("/learners/<learner_id>/day/<int:day>/report", methods=["GET", "POST"])
def generate_report(learner_id: str, day: int):
    assistant = get_assistant()
    learner = assistant.get_learner(learner_id)
    if not learner:
        abort(404)

    report = assistant.store.load_report(learner_id, day)
    if request.method == "POST" or report is None:
        progress = assistant.store.load_progress(learner_id, day)
        if not progress:
            flash("No progress recorded yet — take the quiz first.", "error")
            return redirect(url_for("quiz", learner_id=learner_id, day=day))
        try:
            report = assistant.generate_report(learner_id, day)
            flash(f"Report generated for Day {day}.", "success")
        except Exception as e:
            flash(f"Failed to generate report: {e}", "error")
            return redirect(url_for("day_content", learner_id=learner_id, day=day))

    return render_template(
        "report.html", learner=learner, day=day, report=report
    )


@app.errorhandler(404)
def not_found(_):
    return render_template("error.html", message="Page not found."), 404


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5000"))
    app.run(host="127.0.0.1", port=port, debug=True)
