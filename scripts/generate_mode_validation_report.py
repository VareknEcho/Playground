import argparse
import json
import random
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import main  # noqa: E402


TRACK_SEQUENCE = ("Core 1", "Core 2")
MODE_SEQUENCE = ("drill", "study", "mock")
DIFFICULTY_SEQUENCE = ("easy", "medium", "hard")
PBQ_LIKE_TYPES = {"pbq_style", "pbq_match", "terminal_sim"}


def parse_args():
    parser = argparse.ArgumentParser(description="Simulate headless A+ sessions and report selector behavior by mode.")
    parser.add_argument("--sessions", type=int, default=100, help="Sessions to simulate per track/mode combination.")
    parser.add_argument("--seed", type=int, default=1201202, help="Base random seed for repeatable runs.")
    parser.add_argument("--top-n", type=int, default=5, help="How many repeated objectives/questions to include in the report.")
    return parser.parse_args()


def safe_ratio(numerator, denominator):
    return numerator / denominator if denominator else 0.0


def objective_label(app, objective, core):
    metadata = app.objective_metadata_lookup(core).get(objective, {})
    return {
        "objective": objective,
        "objective_id": metadata.get("objective_id", objective),
        "objective_title": metadata.get("objective_title", objective),
    }


def build_track_weak_objectives(app, track, top_n):
    weakness_scores = app.get_objective_weakness_scores(track)
    ranked = sorted(
        ((objective, score) for objective, score in weakness_scores.items() if score > 0),
        key=lambda item: (-item[1], item[0]),
    )[:top_n]

    weak_rows = []
    for objective, score in ranked:
        row = objective_label(app, objective, track["core"])
        row["weakness_score"] = round(score, 4)
        weak_rows.append(row)
    return weak_rows


def session_seed(base_seed, track_index, mode_index, session_index):
    return base_seed + (track_index * 100000) + (mode_index * 1000) + session_index


def simulate_mode(track_name, mode_key, sessions_to_run, base_seed, top_n):
    app = main.QuizApp.create_headless()
    track = main.TRACKS[track_name]
    mode = next(item for item in main.MODE_TEMPLATES if item["key"] == mode_key)
    weak_rows = build_track_weak_objectives(app, track, top_n)
    weak_objectives = {row["objective"] for row in weak_rows}

    resolved_mode = None
    total_question_slots = 0
    total_interactive = 0
    total_pbq_like = 0
    total_unique_objectives = 0
    total_unique_domains = 0
    total_weak_questions = 0
    sessions_with_weak_objectives = 0
    hard_questions_in_weak_objectives = 0
    weak_objective_question_slots = 0
    domain_counts = Counter()
    objective_counts = Counter()
    question_counts = Counter()
    difficulty_counts = Counter()
    objective_presence = Counter()
    question_presence = Counter()
    weak_objective_presence = Counter()
    previous_question_set = None
    previous_objective_set = None
    question_overlap_ratios = []
    objective_overlap_ratios = []

    mode_index = MODE_SEQUENCE.index(mode_key)
    track_index = TRACK_SEQUENCE.index(track_name)

    for session_index in range(sessions_to_run):
        random.seed(session_seed(base_seed, track_index, mode_index, session_index))
        _available_count, resolved_mode, _blueprint, session_questions = app.prepare_session_selection(track, mode)
        if not session_questions:
            continue

        question_ids = [question["question"] for question in session_questions]
        objective_ids = [question.get("objective", "Unknown Objective") for question in session_questions]
        unique_objectives = set(objective_ids)
        unique_domains = {question.get("domain", "Unknown Domain") for question in session_questions}

        total_question_slots += len(session_questions)
        total_unique_objectives += len(unique_objectives)
        total_unique_domains += len(unique_domains)

        session_weak_count = 0
        for question in session_questions:
            question_type = question.get("question_type", "multiple_choice")
            difficulty = question.get("difficulty", "medium")
            domain = question.get("domain", "Unknown Domain")
            objective = question.get("objective", "Unknown Objective")
            prompt = question["question"]

            domain_counts[domain] += 1
            objective_counts[objective] += 1
            question_counts[prompt] += 1
            difficulty_counts[difficulty] += 1
            if question_type != "multiple_choice":
                total_interactive += 1
            if question_type in PBQ_LIKE_TYPES:
                total_pbq_like += 1

            if objective in weak_objectives:
                session_weak_count += 1
                weak_objective_question_slots += 1
                if difficulty == "hard":
                    hard_questions_in_weak_objectives += 1

        if session_weak_count:
            sessions_with_weak_objectives += 1

        total_weak_questions += session_weak_count

        for objective in unique_objectives:
            objective_presence[objective] += 1
            if objective in weak_objectives:
                weak_objective_presence[objective] += 1
        for prompt in set(question_ids):
            question_presence[prompt] += 1

        current_question_set = set(question_ids)
        current_objective_set = unique_objectives
        if previous_question_set is not None:
            question_overlap_ratios.append(safe_ratio(len(current_question_set & previous_question_set), len(current_question_set)))
        if previous_objective_set is not None:
            objective_overlap_ratios.append(safe_ratio(len(current_objective_set & previous_objective_set), len(current_objective_set)))
        previous_question_set = current_question_set
        previous_objective_set = current_objective_set

    sessions_ran = sessions_to_run if resolved_mode is not None else 0
    question_count = resolved_mode["count"] if resolved_mode is not None else 0
    total_sessions = max(sessions_ran, 1)
    metadata_lookup = app.objective_metadata_lookup(track["core"])

    objective_distribution = []
    for objective, count in objective_counts.most_common():
        metadata = metadata_lookup.get(objective, {})
        objective_distribution.append(
            {
                "objective": objective,
                "objective_id": metadata.get("objective_id", objective),
                "objective_title": metadata.get("objective_title", objective),
                "occurrences": count,
                "average_per_session": round(count / total_sessions, 2),
                "session_presence_rate": round(safe_ratio(objective_presence[objective], total_sessions), 4),
            }
        )

    question_distribution = [
        {
            "question": prompt,
            "occurrences": count,
            "average_per_session": round(count / total_sessions, 2),
            "session_presence_rate": round(safe_ratio(question_presence[prompt], total_sessions), 4),
        }
        for prompt, count in question_counts.most_common()
    ]

    weak_objective_distribution = []
    for row in weak_rows:
        presence = weak_objective_presence[row["objective"]]
        occurrences = objective_counts[row["objective"]]
        weak_objective_distribution.append(
            {
                **row,
                "occurrences": occurrences,
                "average_per_session": round(occurrences / total_sessions, 2),
                "session_presence_rate": round(safe_ratio(presence, total_sessions), 4),
            }
        )

    return {
        "track": track_name,
        "mode_key": mode_key,
        "mode_label": mode["label"],
        "sessions_simulated": sessions_ran,
        "questions_per_session": question_count,
        "average_unique_objectives": round(total_unique_objectives / total_sessions, 2),
        "average_unique_domains": round(total_unique_domains / total_sessions, 2),
        "average_interactive_questions": round(total_interactive / total_sessions, 2),
        "average_pbq_like_questions": round(total_pbq_like / total_sessions, 2),
        "average_difficulty_counts": {
            level: round(difficulty_counts[level] / total_sessions, 2)
            for level in DIFFICULTY_SEQUENCE
        },
        "average_domain_counts": {
            domain: round(count / total_sessions, 2)
            for domain, count in sorted(domain_counts.items())
        },
        "weak_objectives": weak_objective_distribution,
        "weak_objective_exposure": {
            "average_questions_per_session": round(total_weak_questions / total_sessions, 2),
            "average_share": round(safe_ratio(total_weak_questions, total_question_slots), 4),
            "session_presence_rate": round(safe_ratio(sessions_with_weak_objectives, total_sessions), 4),
            "hard_share_within_weak_objectives": round(
                safe_ratio(hard_questions_in_weak_objectives, weak_objective_question_slots), 4
            ),
        },
        "repeat_metrics": {
            "question_repeat_rate": round(
                1.0 - safe_ratio(len(question_counts), total_question_slots),
                4,
            ),
            "objective_repeat_rate": round(
                1.0 - safe_ratio(len(objective_counts), sum(objective_counts.values())),
                4,
            ),
            "average_question_overlap_with_previous_session": round(
                safe_ratio(sum(question_overlap_ratios), len(question_overlap_ratios)),
                4,
            ),
            "average_objective_overlap_with_previous_session": round(
                safe_ratio(sum(objective_overlap_ratios), len(objective_overlap_ratios)),
                4,
            ),
        },
        "top_repeated_objectives": objective_distribution[:top_n],
        "top_repeated_questions": question_distribution[:top_n],
    }


def build_report_data(args):
    reports = []
    for track_name in TRACK_SEQUENCE:
        for mode_key in MODE_SEQUENCE:
            reports.append(
                simulate_mode(
                    track_name=track_name,
                    mode_key=mode_key,
                    sessions_to_run=args.sessions,
                    base_seed=args.seed,
                    top_n=args.top_n,
                )
            )

    return {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "parameters": {
            "sessions_per_mode": args.sessions,
            "base_seed": args.seed,
            "top_n": args.top_n,
        },
        "reports": reports,
    }


def build_markdown_report(report_data):
    lines = [
        "# Mode Validation Report\n\n",
        f"Generated: {report_data['generated_at_utc']}\n\n",
        "## Parameters\n\n",
        f"- Sessions per track/mode: {report_data['parameters']['sessions_per_mode']}\n",
        f"- Base seed: {report_data['parameters']['base_seed']}\n",
        f"- Top repeated items shown: {report_data['parameters']['top_n']}\n\n",
        "## Summary Matrix\n\n",
        "| Track | Mode | Q/Session | Easy | Medium | Hard | Interactive | PBQ-like | Unique Objectives | Weak Share | Question Repeat | Prev Session Overlap |\n",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|\n",
    ]

    for report in report_data["reports"]:
        difficulty = report["average_difficulty_counts"]
        lines.append(
            f"| {report['track']} | {report['mode_label']} | {report['questions_per_session']} | "
            f"{difficulty['easy']} | {difficulty['medium']} | {difficulty['hard']} | "
            f"{report['average_interactive_questions']} | {report['average_pbq_like_questions']} | "
            f"{report['average_unique_objectives']} | {report['weak_objective_exposure']['average_share']} | "
            f"{report['repeat_metrics']['question_repeat_rate']} | "
            f"{report['repeat_metrics']['average_question_overlap_with_previous_session']} |\n"
        )

    for report in report_data["reports"]:
        lines.append(f"\n## {report['track']} | {report['mode_label']}\n\n")
        lines.append(
            f"- Questions per session: {report['questions_per_session']}\n"
            f"- Average unique objectives: {report['average_unique_objectives']}\n"
            f"- Average unique domains: {report['average_unique_domains']}\n"
            f"- Average interactive questions: {report['average_interactive_questions']}\n"
            f"- Average PBQ-like questions: {report['average_pbq_like_questions']}\n"
            f"- Weak-objective exposure: {report['weak_objective_exposure']['average_questions_per_session']} questions/session "
            f"({report['weak_objective_exposure']['average_share']} share)\n"
            f"- Hard share within weak objectives: {report['weak_objective_exposure']['hard_share_within_weak_objectives']}\n"
            f"- Question repeat rate: {report['repeat_metrics']['question_repeat_rate']}\n"
            f"- Objective repeat rate: {report['repeat_metrics']['objective_repeat_rate']}\n"
            f"- Average overlap with previous session: {report['repeat_metrics']['average_question_overlap_with_previous_session']}\n\n"
        )

        lines.append("### Average Domain Mix\n\n")
        for domain, average_count in report["average_domain_counts"].items():
            share = round(safe_ratio(average_count, report["questions_per_session"]), 4)
            lines.append(f"- {domain}: {average_count} avg questions ({share} share)\n")

        lines.append("\n### Weak Objectives\n\n")
        if report["weak_objectives"]:
            for row in report["weak_objectives"]:
                lines.append(
                    f"- `{row['objective_id']}` {row['objective_title']}: weakness={row['weakness_score']}, "
                    f"avg/session={row['average_per_session']}, presence={row['session_presence_rate']}\n"
                )
        else:
            lines.append("- None based on current progress.\n")

        lines.append("\n### Top Repeated Objectives\n\n")
        for row in report["top_repeated_objectives"]:
            lines.append(
                f"- `{row['objective_id']}` {row['objective_title']}: occurrences={row['occurrences']}, "
                f"avg/session={row['average_per_session']}, presence={row['session_presence_rate']}\n"
            )

        lines.append("\n### Top Repeated Questions\n\n")
        for row in report["top_repeated_questions"]:
            lines.append(
                f"- {row['question']}: occurrences={row['occurrences']}, "
                f"avg/session={row['average_per_session']}, presence={row['session_presence_rate']}\n"
            )

    return "".join(lines)


def write_outputs(output_dir, report_data):
    output_dir.mkdir(parents=True, exist_ok=True)
    markdown_path = output_dir / "mode_validation_report.md"
    json_path = output_dir / "mode_validation_report.json"

    markdown_path.write_text(build_markdown_report(report_data), encoding="utf-8")
    json_path.write_text(json.dumps(report_data, indent=2), encoding="utf-8")
    return markdown_path, json_path


def main_entry():
    args = parse_args()
    report_data = build_report_data(args)
    markdown_path, json_path = write_outputs(PROJECT_ROOT / "reports", report_data)
    print(f"Wrote Markdown report: {markdown_path}")
    print(f"Wrote JSON report: {json_path}")
    print(
        "Summary: "
        f"{len(report_data['reports'])} track/mode reports, "
        f"{report_data['parameters']['sessions_per_mode']} sessions each, "
        f"seed {report_data['parameters']['base_seed']}."
    )


if __name__ == "__main__":
    main_entry()
