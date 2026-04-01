import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import questions  # noqa: E402


TARGET_TYPES = {"multiple_choice", "pbq_style", "multiple_response"}
CORE_SEQUENCE = {"Core 1": 1, "Core 2": 2}


def parse_objective_sort_key(objective_id):
    exam_code, sub_id = objective_id.split(" ", 1)
    exam_rank = 1 if exam_code == "220-1201" else 2 if exam_code == "220-1202" else 99

    if sub_id == "TM":
        return (exam_rank, 999, 999)

    major, minor = sub_id.split(".")
    return (exam_rank, int(major), int(minor))


def is_target_question(question):
    question_type = question.get("question_type", "multiple_choice")
    return question_type in TARGET_TYPES and question.get("style") == "scenario"


def build_gap_entry(index, question):
    has_clue = bool(question.get("key_clue"))
    has_rationales = bool(question.get("option_rationales"))
    return {
        "question_number": index + 1,
        "question_type": question.get("question_type", "multiple_choice"),
        "prompt": question.get("question", ""),
        "has_key_clue": has_clue,
        "has_option_rationales": has_rationales,
        "missing": [
            field
            for field, present in (
                ("key_clue", has_clue),
                ("option_rationales", has_rationales),
            )
            if not present
        ],
    }


def build_objective_entry(question):
    return {
        "objective_id": question["objective_id"],
        "objective_title": question["objective_title"],
        "objective": question["objective"],
        "core": question["core"],
        "formal": bool(question.get("objective_formal", False)),
        "scenario_choice_questions": 0,
        "questions_with_key_clue": 0,
        "questions_with_option_rationales": 0,
        "fully_coached_questions": 0,
        "gaps": [],
        "question_type_counts": Counter(),
    }


def summarize_objectives():
    by_objective = {}
    target_questions = []

    for index, question in enumerate(questions.questions):
        if not is_target_question(question):
            continue

        objective_id = question["objective_id"]
        entry = by_objective.setdefault(objective_id, build_objective_entry(question))
        entry["scenario_choice_questions"] += 1
        entry["question_type_counts"][question.get("question_type", "multiple_choice")] += 1

        has_clue = bool(question.get("key_clue"))
        has_rationales = bool(question.get("option_rationales"))
        if has_clue:
            entry["questions_with_key_clue"] += 1
        if has_rationales:
            entry["questions_with_option_rationales"] += 1
        if has_clue and has_rationales:
            entry["fully_coached_questions"] += 1
        else:
            entry["gaps"].append(build_gap_entry(index, question))

        target_questions.append(question)

    rows = []
    for objective_id, entry in sorted(by_objective.items(), key=lambda item: parse_objective_sort_key(item[0])):
        row = {
            "objective_id": objective_id,
            "objective_title": entry["objective_title"],
            "objective": entry["objective"],
            "core": entry["core"],
            "formal": entry["formal"],
            "scenario_choice_questions": entry["scenario_choice_questions"],
            "questions_with_key_clue": entry["questions_with_key_clue"],
            "questions_with_option_rationales": entry["questions_with_option_rationales"],
            "fully_coached_questions": entry["fully_coached_questions"],
            "questions_missing_any_teaching": len(entry["gaps"]),
            "question_type_counts": dict(entry["question_type_counts"]),
            "gaps": entry["gaps"],
        }
        rows.append(row)

    return rows, target_questions


def build_core_summary(rows):
    summary = {}
    for core in CORE_SEQUENCE:
        core_rows = [row for row in rows if row["core"] == core and row["formal"]]
        summary[core] = {
            "objectives": len(core_rows),
            "scenario_choice_questions": sum(row["scenario_choice_questions"] for row in core_rows),
            "questions_with_key_clue": sum(row["questions_with_key_clue"] for row in core_rows),
            "questions_with_option_rationales": sum(row["questions_with_option_rationales"] for row in core_rows),
            "fully_coached_questions": sum(row["fully_coached_questions"] for row in core_rows),
            "questions_missing_any_teaching": sum(row["questions_missing_any_teaching"] for row in core_rows),
        }
    return summary


def build_report_data():
    rows, target_questions = summarize_objectives()
    core_summary = build_core_summary(rows)

    totals = {
        "questions_total": len(questions.questions),
        "scenario_choice_questions": len(target_questions),
        "questions_with_key_clue": sum(1 for question in target_questions if question.get("key_clue")),
        "questions_with_option_rationales": sum(1 for question in target_questions if question.get("option_rationales")),
        "fully_coached_questions": sum(
            1 for question in target_questions if question.get("key_clue") and question.get("option_rationales")
        ),
        "questions_missing_any_teaching": sum(
            1 for question in target_questions if not question.get("key_clue") or not question.get("option_rationales")
        ),
    }

    objectives_with_gaps = [
        row for row in rows if row["formal"] and row["questions_missing_any_teaching"] > 0
    ]

    return {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "totals": totals,
        "core_summary": core_summary,
        "objectives_with_gaps": objectives_with_gaps,
        "objectives": rows,
    }


def build_markdown_table(rows):
    header = (
        "| Objective ID | Title | Scenario Choice | Key Clue | Option Rationales | Fully Coached | Missing Any |\n"
    )
    separator = "|---|---|---:|---:|---:|---:|---:|\n"
    lines = [header, separator]
    for row in rows:
        lines.append(
            "| {objective_id} | {objective_title} | {scenario_choice_questions} | {questions_with_key_clue} | {questions_with_option_rationales} | {fully_coached_questions} | {questions_missing_any_teaching} |\n".format(
                **row
            )
        )
    return "".join(lines)


def build_markdown_report(report_data):
    totals = report_data["totals"]
    lines = [
        "# Explanation Coverage Report\n\n",
        f"Generated: {report_data['generated_at_utc']}\n\n",
        "## Summary\n\n",
        f"- Total questions in bank: {totals['questions_total']}\n",
        f"- Scenario choice questions audited: {totals['scenario_choice_questions']}\n",
        f"- Questions with `key_clue`: {totals['questions_with_key_clue']}\n",
        f"- Questions with `option_rationales`: {totals['questions_with_option_rationales']}\n",
        f"- Fully coached questions: {totals['fully_coached_questions']}\n",
        f"- Questions still missing any teaching field: {totals['questions_missing_any_teaching']}\n\n",
        "## Core Summary\n\n",
        "| Core | Objectives | Scenario Choice | Key Clue | Option Rationales | Fully Coached | Missing Any |\n",
        "|---|---:|---:|---:|---:|---:|---:|\n",
    ]

    for core in sorted(report_data["core_summary"], key=lambda item: CORE_SEQUENCE[item]):
        summary = report_data["core_summary"][core]
        lines.append(
            f"| {core} | {summary['objectives']} | {summary['scenario_choice_questions']} | {summary['questions_with_key_clue']} | {summary['questions_with_option_rationales']} | {summary['fully_coached_questions']} | {summary['questions_missing_any_teaching']} |\n"
        )

    lines.append("\n## Objectives With Remaining Teaching Gaps\n\n")
    if report_data["objectives_with_gaps"]:
        for row in sorted(
            report_data["objectives_with_gaps"],
            key=lambda item: (-item["questions_missing_any_teaching"], parse_objective_sort_key(item["objective_id"])),
        ):
            type_counts = ", ".join(
                f"{question_type} {count}"
                for question_type, count in sorted(row["question_type_counts"].items())
            )
            lines.append(
                f"- `{row['objective_id']}` {row['objective_title']}: remaining={row['questions_missing_any_teaching']} of {row['scenario_choice_questions']} ({type_counts})\n"
            )
            for gap in row["gaps"][:4]:
                lines.append(
                    f"  - Q{gap['question_number']} `{gap['question_type']}` missing {', '.join(gap['missing'])}: {gap['prompt']}\n"
                )
    else:
        lines.append("- None\n")

    lines.append("\n## Full Objective Table\n\n")
    lines.append(build_markdown_table([row for row in report_data["objectives"] if row["formal"]]))
    return "".join(lines)


def main():
    report_data = build_report_data()
    reports_dir = PROJECT_ROOT / "reports"
    reports_dir.mkdir(exist_ok=True)

    markdown_path = reports_dir / "explanation_coverage_report.md"
    json_path = reports_dir / "explanation_coverage_report.json"

    markdown_path.write_text(build_markdown_report(report_data), encoding="utf-8")
    json_path.write_text(json.dumps(report_data, indent=2), encoding="utf-8")

    print(f"Wrote {markdown_path}")
    print(f"Wrote {json_path}")


if __name__ == "__main__":
    main()
