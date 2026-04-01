import json
import random
import sys
import tempfile
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import main  # noqa: E402


OUTPUT_MD = PROJECT_ROOT / "reports" / "core2_seeded_reporting_validation.md"
OUTPUT_JSON = PROJECT_ROOT / "reports" / "core2_seeded_reporting_validation.json"
VALIDATION_SEED = 1202202
VALIDATION_TRACK = main.TRACKS["Core 2"]
SESSION_PLAN = [
    ("drill", 2),
    ("study", 2),
    ("mock", 2),
]

PROFILE_LABELS = {
    "220-1202 3.1": "weak_high_confidence",
    "220-1202 2.8": "weak_low_confidence",
    "220-1202 1.4": "improving",
    "220-1202 2.1": "strong_high_confidence",
    "220-1202 1.2": "average",
    "220-1202 4.5": "average_declining",
}

SEED_HISTORY_ROWS = [
    {
        "mode_key": "study",
        "objective_counts": {
            "220-1202 3.1": (1, 4, 2, 1),
            "220-1202 2.8": (0, 1, 1, 1),
            "220-1202 1.4": (1, 2, 1, 1),
            "220-1202 2.1": (3, 4, 1, 0),
            "220-1202 1.2": (2, 3, 1, 0),
            "220-1202 4.5": (2, 3, 1, 0),
        },
    },
    {
        "mode_key": "drill",
        "objective_counts": {
            "220-1202 3.1": (1, 3, 1, 1),
            "220-1202 1.4": (1, 2, 1, 1),
            "220-1202 2.1": (3, 3, 1, 0),
            "220-1202 1.2": (2, 3, 1, 0),
            "220-1202 4.5": (2, 3, 1, 0),
        },
    },
    {
        "mode_key": "study",
        "objective_counts": {
            "220-1202 3.1": (2, 4, 2, 1),
            "220-1202 2.8": (0, 1, 1, 1),
            "220-1202 1.4": (2, 3, 1, 1),
            "220-1202 2.1": (3, 4, 1, 0),
            "220-1202 1.2": (2, 3, 1, 0),
            "220-1202 4.5": (2, 3, 1, 0),
        },
    },
    {
        "mode_key": "study",
        "objective_counts": {
            "220-1202 3.1": (2, 4, 2, 1),
            "220-1202 1.4": (3, 4, 2, 1),
            "220-1202 2.1": (4, 4, 1, 0),
            "220-1202 1.2": (2, 3, 1, 0),
            "220-1202 4.5": (1, 2, 1, 0),
        },
    },
    {
        "mode_key": "mock",
        "objective_counts": {
            "220-1202 3.1": (2, 5, 2, 1),
            "220-1202 1.4": (4, 4, 2, 1),
            "220-1202 2.1": (4, 4, 1, 0),
            "220-1202 1.2": (3, 4, 1, 0),
            "220-1202 4.5": (1, 2, 1, 0),
        },
    },
]

OBJECTIVE_MODE_PROBABILITIES = {
    "220-1202 3.1": {"drill": 0.45, "study": 0.35, "mock": 0.25},
    "220-1202 2.8": {"drill": 0.4, "study": 0.35, "mock": 0.2},
    "220-1202 1.4": {"drill": 0.85, "study": 0.8, "mock": 0.75},
    "220-1202 2.1": {"drill": 0.9, "study": 0.9, "mock": 0.88},
    "220-1202 1.2": {"drill": 0.7, "study": 0.65, "mock": 0.6},
    "220-1202 4.5": {"drill": 0.6, "study": 0.55, "mock": 0.5},
}


def objective_metadata_map(app):
    metadata = {}
    for question in app.question_bank:
        if question.get("core") != "Core 2":
            continue
        objective_id = question.get("objective_id")
        objective = question.get("objective")
        if objective_id and objective and objective_id not in metadata:
            metadata[objective_id] = {
                "objective": objective,
                "objective_id": objective_id,
                "objective_title": question.get("objective_title", objective),
            }
    return metadata


def mode_label(mode_key):
    return next(mode["label"] for mode in main.MODE_TEMPLATES if mode["key"] == mode_key)


def build_seed_session(app, metadata_map, timestamp, mode_key, objective_counts):
    objective_results = {}
    total_questions = 0
    total_points = 0.0
    interactive_count = 0
    interactive_points = 0.0
    pbq_like_count = 0
    pbq_like_points = 0.0

    for objective_id, (correct, total, interactive, pbq_like) in objective_counts.items():
        metadata = metadata_map[objective_id]
        percentage = round((correct / total) * 100) if total else 0
        objective_results[metadata["objective"]] = {
            "objective_id": objective_id,
            "objective_title": metadata["objective_title"],
            "points": float(correct),
            "total": total,
            "interactive": interactive,
            "pbq_like": pbq_like,
            "percentage": percentage,
        }
        total_questions += total
        total_points += float(correct)
        interactive_count += interactive
        interactive_points += (interactive * percentage) / 100.0
        pbq_like_count += pbq_like
        pbq_like_points += (pbq_like * percentage) / 100.0

    return app.normalize_session_history_entry(
        {
            "timestamp": timestamp,
            "core": "Core 2",
            "series_code": VALIDATION_TRACK["series_code"],
            "mode_key": mode_key,
            "mode_label": mode_label(mode_key),
            "question_count": total_questions,
            "score_percentage": round((total_points / total_questions) * 100) if total_questions else 0,
            "objective_mastery_percentage": round(
                sum(row["percentage"] for row in objective_results.values()) / len(objective_results)
            ) if objective_results else 0,
            "interactive_count": interactive_count,
            "interactive_percentage": round((interactive_points / interactive_count) * 100) if interactive_count else 0,
            "pbq_like_count": pbq_like_count,
            "pbq_like_percentage": round((pbq_like_points / pbq_like_count) * 100) if pbq_like_count else 0,
            "objective_results": objective_results,
        }
    )


def aggregate_objective_progress(app, session_history):
    objectives = {}
    for session in session_history:
        for objective, result in session.get("objective_results", {}).items():
            entry = objectives.setdefault(
                objective,
                app.normalize_user_progress_entry({}),
            )
            attempted = app.safe_progress_int(result.get("total", 0))
            correct = min(
                attempted,
                app.safe_progress_int(round(app.safe_progress_float(result.get("points", 0.0)))),
            )
            entry["attempted"] += attempted
            entry["correct"] += correct
            entry["incorrect"] += max(0, attempted - correct)
            entry["last_updated"] = session.get("timestamp")
    return objectives


def build_seeded_progress(app):
    metadata_map = objective_metadata_map(app)
    session_history = []
    base_timestamp = datetime(2026, 3, 10, 14, 0, tzinfo=timezone.utc)

    for index, row in enumerate(SEED_HISTORY_ROWS):
        timestamp = (base_timestamp + timedelta(days=index * 2)).replace(microsecond=0).isoformat().replace("+00:00", "Z")
        session_history.append(
            build_seed_session(
                app=app,
                metadata_map=metadata_map,
                timestamp=timestamp,
                mode_key=row["mode_key"],
                objective_counts=row["objective_counts"],
            )
        )

    return app.normalize_user_progress(
        {
            "version": 2,
            "sessions_completed": len(session_history),
            "last_updated": session_history[-1]["timestamp"] if session_history else None,
            "objectives": aggregate_objective_progress(app, session_history),
            "session_history": session_history,
        }
    )


def simulate_points(question, mode_key, rng):
    objective_id = question.get("objective_id")
    base_probabilities = OBJECTIVE_MODE_PROBABILITIES.get(objective_id, {})
    probability = base_probabilities.get(mode_key, 0.65)
    roll = rng.random()
    if roll <= probability:
        return 1.0
    if question.get("question_type") != "multiple_choice" and roll <= min(1.0, probability + 0.15):
        return 0.5
    return 0.0


def run_validation_sessions(app):
    session_summaries = []
    seed_counter = 0

    for mode_key, repeats in SESSION_PLAN:
        mode = next(item for item in main.MODE_TEMPLATES if item["key"] == mode_key)
        for _ in range(repeats):
            rng = random.Random(VALIDATION_SEED + seed_counter)
            seed_counter += 1
            available_count, resolved_mode, blueprint, session_questions = app.prepare_session_selection(VALIDATION_TRACK, mode)
            if available_count <= 0 or not session_questions:
                continue

            app.current_track = VALIDATION_TRACK
            app.current_mode = resolved_mode
            app.session_blueprint = blueprint
            app.session_questions = session_questions
            app.responses = []

            total_points = 0.0
            objective_counts = {}
            for question in session_questions:
                points = simulate_points(question, mode_key, rng)
                app.responses.append({"selected": None, "correct": points >= 0.999, "points": points})
                total_points += points
                objective_id = question.get("objective_id", "Unknown Objective")
                objective_counts[objective_id] = objective_counts.get(objective_id, 0) + 1

            app.flagged_questions = set()
            app.update_user_progress_from_session()
            session_summaries.append(
                {
                    "mode": mode_key,
                    "question_count": len(session_questions),
                    "score_percentage": round((total_points / len(session_questions)) * 100) if session_questions else 0,
                    "top_objectives": sorted(objective_counts.items(), key=lambda item: (-item[1], item[0]))[:5],
                }
            )

    return session_summaries


def summarize_recommendations(app):
    core = "Core 2"
    return {
        "readiness_summary": app.build_core_readiness_summary(core),
        "readiness_snapshot": app.build_readiness_snapshot(core),
        "recommended_focus": app.build_recommended_focus_rows(core),
        "most_improved": app.build_most_improved_rows(core),
        "needs_more_reps": app.build_needs_more_reps_rows(core),
    }


def format_insight_row(row):
    rolling = app_format_percentage(row.get("rolling_average"))
    delta = row.get("delta")
    delta_text = "n/a" if delta is None else f"{delta:+.1f}"
    return (
        f"- `{row['objective_id']}` {row['objective_title']}: "
        f"rolling={rolling}, band={row['readiness_band']}, trend={row['trend_label']} ({delta_text}), "
        f"confidence={row['confidence_label']}, next={row['next_step']}"
    )


def app_format_percentage(value):
    if value is None:
        return "n/a"
    if abs(value - round(value)) < 0.05:
        return f"{int(round(value))}%"
    return f"{value:.1f}%"


def build_validation_checks(report_payload, metadata_map):
    pre_improved_ids = [row["objective_id"] for row in report_payload["pre_validation"]["most_improved"]]
    recommended_ids = [row["objective_id"] for row in report_payload["post_validation"]["recommended_focus"]]
    pre_needs_reps_ids = [row["objective_id"] for row in report_payload["pre_validation"]["needs_more_reps"]]
    post_needs_reps_ids = [row["objective_id"] for row in report_payload["post_validation"]["needs_more_reps"]]

    return {
        "weak_high_confidence_in_focus": "220-1202 3.1" in recommended_ids,
        "weak_low_confidence_separated_pre_validation": "220-1202 2.8" in pre_needs_reps_ids,
        "weak_low_confidence_not_in_post_focus_without_confidence": (
            "220-1202 2.8" in post_needs_reps_ids or "220-1202 2.8" in recommended_ids
        ),
        "seeded_improving_objective_surfaces_pre_validation": "220-1202 1.4" in pre_improved_ids,
        "post_validation_most_improved_uses_established_history": all(
            row["confidence_label"] != "Low confidence" for row in report_payload["post_validation"]["most_improved"]
        ),
        "strong_objective_not_flagged_for_focus": "220-1202 2.1" not in recommended_ids,
        "labels": {objective_id: metadata_map[objective_id]["objective_title"] for objective_id in metadata_map},
    }


def write_reports(payload):
    OUTPUT_MD.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_JSON.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    lines = [
        "# Seeded Core 2 Reporting Validation\n\n",
        f"Generated: {payload['generated_at_utc']}\n\n",
        "## Validation Profile\n\n",
        "This report uses a temporary Core 2-only progress profile with:\n\n",
        "- a weak high-confidence objective (`220-1202 3.1`)\n",
        "- a weak low-confidence objective (`220-1202 2.8`)\n",
        "- an improving objective (`220-1202 1.4`)\n",
        "- a strong high-confidence objective (`220-1202 2.1`)\n",
        "- two average objectives (`220-1202 1.2`, `220-1202 4.5`)\n\n",
        (
            f"The script writes the seeded profile to a temporary validation file at "
            f"`{payload['validation_progress_path']}`, runs deterministic Core 2 sessions, "
            f"writes this report, and leaves the real runtime progress file at "
            f"`{payload['real_progress_path']}` untouched.\n\n"
        ),
        "## Seeded Session History\n\n",
    ]

    for session in payload["seeded_history"]:
        lines.append(
            f"- {session['timestamp']} | {session['mode_key']} | "
            f"score={session['score_percentage']}% | objective mastery={session['objective_mastery_percentage']}%\n"
        )

    lines.extend(
        [
            "\n## Simulated Validation Sessions\n\n",
        ]
    )
    for session in payload["simulated_sessions"]:
        top_objectives = ", ".join(f"{objective_id} x{count}" for objective_id, count in session["top_objectives"])
        lines.append(
            f"- {session['mode']} | questions={session['question_count']} | "
            f"score={session['score_percentage']}% | top objectives: {top_objectives}\n"
        )

    lines.extend(
        [
            "\n## Pre-Validation Coaching Output\n\n",
            f"{payload['pre_validation']['readiness_summary']}\n\n",
            "### Recommended Next Focus\n\n",
        ]
    )
    for row in payload["pre_validation"]["recommended_focus"]:
        lines.append(f"{format_insight_row(row)}\n")
    lines.append("\n### Most Improved\n\n")
    for row in payload["pre_validation"]["most_improved"]:
        lines.append(f"{format_insight_row(row)}\n")
    lines.append("\n### Needs More Reps\n\n")
    for row in payload["pre_validation"]["needs_more_reps"]:
        lines.append(f"{format_insight_row(row)}\n")

    lines.extend(
        [
            "\n## Post-Validation Coaching Output\n\n",
            f"{payload['post_validation']['readiness_summary']}\n\n",
            "### Recommended Next Focus\n\n",
        ]
    )
    for row in payload["post_validation"]["recommended_focus"]:
        lines.append(f"{format_insight_row(row)}\n")
    lines.append("\n### Most Improved\n\n")
    for row in payload["post_validation"]["most_improved"]:
        lines.append(f"{format_insight_row(row)}\n")
    lines.append("\n### Needs More Reps\n\n")
    for row in payload["post_validation"]["needs_more_reps"]:
        lines.append(f"{format_insight_row(row)}\n")

    lines.extend(
        [
            "\n## Validation Checks\n\n",
        ]
    )
    for check, passed in payload["validation_checks"].items():
        if check == "labels":
            continue
        lines.append(f"- {check}: {'PASS' if passed else 'FAIL'}\n")

    OUTPUT_MD.write_text("".join(lines), encoding="utf-8")


def create_validation_app(progress_path):
    app = main.QuizApp.create_headless()
    app.progress_store.user_progress_path = str(progress_path)
    app.progress_store.legacy_user_progress_path = None
    app.user_progress = app.load_user_progress()
    return app


def main_entry():
    with tempfile.TemporaryDirectory(prefix="core2_seeded_validation_") as temp_dir:
        progress_path = Path(temp_dir) / "user_progress.json"
        app = create_validation_app(progress_path)
        metadata_map = objective_metadata_map(app)
        seeded_progress = build_seeded_progress(app)
        app.save_user_progress(seeded_progress)
        app = create_validation_app(progress_path)

        pre_validation = summarize_recommendations(app)
        simulated_sessions = run_validation_sessions(app)
        app = create_validation_app(progress_path)
        post_validation = summarize_recommendations(app)

        payload = {
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "seed": VALIDATION_SEED,
            "validation_progress_path": str(progress_path),
            "real_progress_path": main.USER_PROGRESS_PATH,
            "seeded_history": app.normalize_user_progress(seeded_progress).get("session_history", []),
            "simulated_sessions": simulated_sessions,
            "pre_validation": pre_validation,
            "post_validation": post_validation,
        }
        payload["validation_checks"] = build_validation_checks(payload, metadata_map)
        write_reports(payload)
        print(f"Wrote Markdown report: {OUTPUT_MD}")
        print(f"Wrote JSON report: {OUTPUT_JSON}")
        print("Validation completed using an isolated temporary progress file.")


if __name__ == "__main__":
    main_entry()
