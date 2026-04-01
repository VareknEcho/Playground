import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import questions  # noqa: E402


PBQ_LIKE_TYPES = {"pbq_style", "pbq_match", "terminal_sim"}
CORE_SEQUENCE = {"Core 1": 1, "Core 2": 2}
DIFFICULTY_SEQUENCE = ("easy", "medium", "hard")


def parse_objective_sort_key(objective_id):
    exam_code, sub_id = objective_id.split(" ", 1)
    exam_rank = 1 if exam_code == "220-1201" else 2 if exam_code == "220-1202" else 99

    if sub_id == "TM":
        return (exam_rank, 999, 999)

    major, minor = sub_id.split(".")
    return (exam_rank, int(major), int(minor))


def build_objective_entry(question):
    question_type = question.get("question_type", "multiple_choice")
    difficulty = question.get("difficulty", "medium")
    difficulty_source = question.get("difficulty_source", "unknown")
    return {
        "objective_id": question["objective_id"],
        "objective_title": question["objective_title"],
        "objective": question["objective"],
        "core": question["core"],
        "formal": bool(question.get("objective_formal", False)),
        "difficulty_counts": Counter([difficulty]),
        "difficulty_source_counts": Counter([difficulty_source]),
        "question_type_counts": Counter([question_type]),
        "pbq_difficulty_counts": Counter([difficulty]) if question_type in PBQ_LIKE_TYPES else Counter(),
    }


def summarize_objectives():
    by_objective = {}
    for question in questions.questions:
        objective_id = question["objective_id"]
        if objective_id not in by_objective:
            by_objective[objective_id] = build_objective_entry(question)
            continue

        entry = by_objective[objective_id]
        difficulty = question.get("difficulty", "medium")
        difficulty_source = question.get("difficulty_source", "unknown")
        question_type = question.get("question_type", "multiple_choice")

        entry["difficulty_counts"][difficulty] += 1
        entry["difficulty_source_counts"][difficulty_source] += 1
        entry["question_type_counts"][question_type] += 1
        if question_type in PBQ_LIKE_TYPES:
            entry["pbq_difficulty_counts"][difficulty] += 1

    rows = []
    for objective_id, entry in sorted(by_objective.items(), key=lambda item: parse_objective_sort_key(item[0])):
        difficulty_counts = entry["difficulty_counts"]
        source_counts = entry["difficulty_source_counts"]
        pbq_difficulty_counts = entry["pbq_difficulty_counts"]
        total = sum(difficulty_counts.values())
        pbq_total = sum(pbq_difficulty_counts.values())
        rows.append(
            {
                "objective_id": objective_id,
                "objective_title": entry["objective_title"],
                "objective": entry["objective"],
                "core": entry["core"],
                "formal": entry["formal"],
                "total_questions": total,
                "easy_questions": difficulty_counts.get("easy", 0),
                "medium_questions": difficulty_counts.get("medium", 0),
                "hard_questions": difficulty_counts.get("hard", 0),
                "explicit_difficulty_questions": source_counts.get("explicit", 0),
                "heuristic_difficulty_questions": source_counts.get("heuristic", 0),
                "unknown_difficulty_questions": source_counts.get("unknown", 0),
                "pbq_like_questions": pbq_total,
                "pbq_easy_questions": pbq_difficulty_counts.get("easy", 0),
                "pbq_medium_questions": pbq_difficulty_counts.get("medium", 0),
                "pbq_hard_questions": pbq_difficulty_counts.get("hard", 0),
            }
        )
    return rows


def build_core_summary(rows):
    summary = {}
    for core in CORE_SEQUENCE:
        core_rows = [row for row in rows if row["core"] == core and row["formal"]]
        summary[core] = {
            "objectives": len(core_rows),
            "questions_total": sum(row["total_questions"] for row in core_rows),
            "easy_questions": sum(row["easy_questions"] for row in core_rows),
            "medium_questions": sum(row["medium_questions"] for row in core_rows),
            "hard_questions": sum(row["hard_questions"] for row in core_rows),
            "explicit_difficulty_questions": sum(row["explicit_difficulty_questions"] for row in core_rows),
            "heuristic_difficulty_questions": sum(row["heuristic_difficulty_questions"] for row in core_rows),
            "pbq_like_questions": sum(row["pbq_like_questions"] for row in core_rows),
            "pbq_hard_questions": sum(row["pbq_hard_questions"] for row in core_rows),
        }
    return summary


def build_report_data():
    rows = summarize_objectives()
    core_summary = build_core_summary(rows)

    totals = {
        "questions_total": len(questions.questions),
        "easy_questions": sum(1 for question in questions.questions if question.get("difficulty") == "easy"),
        "medium_questions": sum(1 for question in questions.questions if question.get("difficulty") == "medium"),
        "hard_questions": sum(1 for question in questions.questions if question.get("difficulty") == "hard"),
        "explicit_difficulty_questions": sum(
            1 for question in questions.questions if question.get("difficulty_source") == "explicit"
        ),
        "heuristic_difficulty_questions": sum(
            1 for question in questions.questions if question.get("difficulty_source") == "heuristic"
        ),
    }

    objectives_only_easy = [
        row for row in rows if row["formal"] and row["easy_questions"] == row["total_questions"]
    ]
    objectives_without_hard = [
        row for row in rows if row["formal"] and row["hard_questions"] == 0
    ]
    objectives_heuristic_dominant = [
        row
        for row in rows
        if row["formal"] and row["heuristic_difficulty_questions"] > row["explicit_difficulty_questions"]
    ]
    objectives_without_hard_pbq = [
        row
        for row in rows
        if row["formal"] and row["pbq_like_questions"] > 0 and row["pbq_hard_questions"] == 0
    ]

    return {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "totals": totals,
        "core_summary": core_summary,
        "objectives_only_easy": objectives_only_easy,
        "objectives_without_hard": objectives_without_hard,
        "objectives_heuristic_dominant": objectives_heuristic_dominant,
        "objectives_without_hard_pbq": objectives_without_hard_pbq,
        "objectives": rows,
    }


def build_markdown_table(rows):
    header = (
        "| Objective ID | Title | Total | Easy | Medium | Hard | Explicit | Heuristic | PBQ-like | PBQ Hard |\n"
    )
    separator = "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|\n"
    lines = [header, separator]
    for row in rows:
        lines.append(
            "| {objective_id} | {objective_title} | {total_questions} | {easy_questions} | {medium_questions} | {hard_questions} | {explicit_difficulty_questions} | {heuristic_difficulty_questions} | {pbq_like_questions} | {pbq_hard_questions} |\n".format(
                **row
            )
        )
    return "".join(lines)


def build_markdown_report(report_data):
    lines = [
        "# Difficulty Distribution Report\n\n",
        f"Generated: {report_data['generated_at_utc']}\n\n",
        "## Summary\n\n",
        f"- Total questions: {report_data['totals']['questions_total']}\n",
        f"- Easy questions: {report_data['totals']['easy_questions']}\n",
        f"- Medium questions: {report_data['totals']['medium_questions']}\n",
        f"- Hard questions: {report_data['totals']['hard_questions']}\n",
        f"- Explicit difficulty questions: {report_data['totals']['explicit_difficulty_questions']}\n",
        f"- Heuristic difficulty questions: {report_data['totals']['heuristic_difficulty_questions']}\n\n",
        "## Core Difficulty Summary\n\n",
        "| Core | Objectives | Questions | Easy | Medium | Hard | Explicit | Heuristic | PBQ-like | PBQ Hard |\n",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|\n",
    ]

    for core in sorted(report_data["core_summary"], key=lambda item: CORE_SEQUENCE[item]):
        summary = report_data["core_summary"][core]
        lines.append(
            f"| {core} | {summary['objectives']} | {summary['questions_total']} | {summary['easy_questions']} | {summary['medium_questions']} | {summary['hard_questions']} | {summary['explicit_difficulty_questions']} | {summary['heuristic_difficulty_questions']} | {summary['pbq_like_questions']} | {summary['pbq_hard_questions']} |\n"
        )

    lines.append("\n## Objectives With Only Easy Items\n\n")
    if report_data["objectives_only_easy"]:
        for row in report_data["objectives_only_easy"]:
            lines.append(
                f"- `{row['objective_id']}` {row['objective_title']}: total={row['total_questions']}\n"
            )
    else:
        lines.append("- None\n")

    lines.append("\n## Objectives Without Hard Items\n\n")
    if report_data["objectives_without_hard"]:
        for row in report_data["objectives_without_hard"]:
            lines.append(
                f"- `{row['objective_id']}` {row['objective_title']}: easy={row['easy_questions']}, medium={row['medium_questions']}, explicit={row['explicit_difficulty_questions']}, heuristic={row['heuristic_difficulty_questions']}\n"
            )
    else:
        lines.append("- None\n")

    lines.append("\n## Objectives Where Heuristic Difficulty Dominates\n\n")
    if report_data["objectives_heuristic_dominant"]:
        for row in report_data["objectives_heuristic_dominant"]:
            lines.append(
                f"- `{row['objective_id']}` {row['objective_title']}: explicit={row['explicit_difficulty_questions']}, heuristic={row['heuristic_difficulty_questions']}\n"
            )
    else:
        lines.append("- None\n")

    lines.append("\n## Objectives With PBQ-like Items But No Hard PBQs\n\n")
    if report_data["objectives_without_hard_pbq"]:
        for row in report_data["objectives_without_hard_pbq"]:
            lines.append(
                f"- `{row['objective_id']}` {row['objective_title']}: pbq-like={row['pbq_like_questions']}, pbq hard={row['pbq_hard_questions']}\n"
            )
    else:
        lines.append("- None\n")

    for core in sorted(report_data["core_summary"], key=lambda item: CORE_SEQUENCE[item]):
        core_rows = [row for row in report_data["objectives"] if row["core"] == core and row["formal"]]
        lines.append(f"\n## {core} Difficulty Matrix\n\n")
        lines.append(build_markdown_table(core_rows))

    return "".join(lines)


def write_outputs(output_dir):
    report_data = build_report_data()
    output_dir.mkdir(parents=True, exist_ok=True)

    markdown_path = output_dir / "difficulty_distribution_report.md"
    json_path = output_dir / "difficulty_distribution_report.json"

    markdown_path.write_text(build_markdown_report(report_data), encoding="utf-8")
    json_path.write_text(json.dumps(report_data, indent=2), encoding="utf-8")
    return report_data, markdown_path, json_path


def main():
    output_dir = PROJECT_ROOT / "reports"
    report_data, markdown_path, json_path = write_outputs(output_dir)
    print(f"Wrote Markdown report: {markdown_path}")
    print(f"Wrote JSON report: {json_path}")
    print(
        "Summary: "
        f"{report_data['totals']['questions_total']} questions, "
        f"{report_data['totals']['explicit_difficulty_questions']} explicit difficulty tags, "
        f"{len(report_data['objectives_heuristic_dominant'])} heuristic-dominant objectives."
    )


if __name__ == "__main__":
    main()
