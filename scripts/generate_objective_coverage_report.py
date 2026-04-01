import argparse
import json
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import questions  # noqa: E402


INTERACTIVE_TYPES = {"multiple_response", "pbq_match", "terminal_sim", "pbq_style"}
PBQ_LIKE_TYPES = {"pbq_style", "pbq_match", "terminal_sim"}
CORE_SEQUENCE = {"Core 1": 1, "Core 2": 2}


def parse_objective_sort_key(objective_id):
    exam_code, sub_id = objective_id.split(" ", 1)
    exam_rank = 1 if exam_code == "220-1201" else 2 if exam_code == "220-1202" else 99

    if sub_id == "TM":
        return (exam_rank, 999, 999)

    major, minor = sub_id.split(".")
    return (exam_rank, int(major), int(minor))


def build_objective_entry(question):
    question_type = question.get("question_type", "multiple_choice")
    return {
        "objective_id": question["objective_id"],
        "objective_title": question["objective_title"],
        "objective": question["objective"],
        "core": question["core"],
        "formal": bool(question.get("objective_formal", False)),
        "source_counts": Counter([question.get("objective_source", "unknown")]),
        "question_type_counts": Counter([question_type]),
        "questions": [question["question"]],
    }


def summarize_objectives():
    by_objective = {}
    for question in questions.questions:
        objective_id = question["objective_id"]
        if objective_id not in by_objective:
            by_objective[objective_id] = build_objective_entry(question)
            continue

        entry = by_objective[objective_id]
        entry["question_type_counts"][question.get("question_type", "multiple_choice")] += 1
        entry["source_counts"][question.get("objective_source", "unknown")] += 1
        entry["questions"].append(question["question"])

    metadata_by_objective = questions.OBJECTIVE_METADATA
    objective_rows = []
    for objective_id, entry in sorted(by_objective.items(), key=lambda item: parse_objective_sort_key(item[0])):
        type_counts = entry["question_type_counts"]
        total = sum(type_counts.values())
        multiple_choice = type_counts.get("multiple_choice", 0)
        multiple_response = type_counts.get("multiple_response", 0)
        pbq_match = type_counts.get("pbq_match", 0)
        terminal_sim = type_counts.get("terminal_sim", 0)
        pbq_style = type_counts.get("pbq_style", 0)
        interactive = total - multiple_choice
        pbq_like = pbq_style + pbq_match + terminal_sim

        row = {
            "objective_id": objective_id,
            "objective_title": entry["objective_title"],
            "objective": entry["objective"],
            "core": entry["core"],
            "formal": entry["formal"],
            "total_questions": total,
            "standard_questions": multiple_choice,
            "interactive_questions": interactive,
            "pbq_like_questions": pbq_like,
            "multiple_choice_questions": multiple_choice,
            "multiple_response_questions": multiple_response,
            "pbq_style_questions": pbq_style,
            "pbq_match_questions": pbq_match,
            "terminal_sim_questions": terminal_sim,
            "objective_sources": dict(sorted(entry["source_counts"].items())),
            "question_prompts": entry["questions"],
        }

        metadata = metadata_by_objective.get(objective_id)
        if metadata:
            row["formal"] = bool(metadata.get("formal", False))
            row["objective_title"] = metadata["title"]
            row["objective"] = f"{objective_id}: {metadata['title']}"

        objective_rows.append(row)

    return objective_rows


def build_core_summary(objective_rows):
    formal_objectives = {
        objective_id: meta
        for objective_id, meta in questions.OBJECTIVE_METADATA.items()
        if meta.get("formal")
    }
    covered_formal = {row["objective_id"] for row in objective_rows if row["formal"]}
    missing_formal = sorted(set(formal_objectives) - covered_formal, key=parse_objective_sort_key)

    core_summary = {}
    for core in CORE_SEQUENCE:
        core_rows = [row for row in objective_rows if row["core"] == core and row["formal"]]
        core_formal_ids = [
            objective_id
            for objective_id, meta in formal_objectives.items()
            if objective_id.startswith("220-1201" if core == "Core 1" else "220-1202")
        ]
        core_missing = sorted(set(core_formal_ids) - {row["objective_id"] for row in core_rows}, key=parse_objective_sort_key)
        core_summary[core] = {
            "formal_objectives_total": len(core_formal_ids),
            "formal_objectives_covered": len(core_formal_ids) - len(core_missing),
            "missing_formal_objectives": core_missing,
            "questions_total": sum(row["total_questions"] for row in core_rows),
            "standard_questions": sum(row["standard_questions"] for row in core_rows),
            "interactive_questions": sum(row["interactive_questions"] for row in core_rows),
            "pbq_like_questions": sum(row["pbq_like_questions"] for row in core_rows),
        }

    return core_summary, missing_formal


def build_report_data():
    objective_rows = summarize_objectives()
    core_summary, missing_formal = build_core_summary(objective_rows)

    thin_objectives = [
        row for row in objective_rows if row["formal"] and row["total_questions"] <= 2
    ]
    no_pbq_coverage = [
        row for row in objective_rows if row["formal"] and row["pbq_like_questions"] == 0
    ]
    no_interactive_coverage = [
        row for row in objective_rows if row["formal"] and row["interactive_questions"] == 0
    ]
    non_formal_rows = [row for row in objective_rows if not row["formal"]]

    totals = {
        "questions_total": len(questions.questions),
        "explicit_questions": sum(1 for q in questions.questions if q.get("objective_source") == "explicit"),
        "interactive_questions": sum(1 for q in questions.questions if q.get("question_type", "multiple_choice") in INTERACTIVE_TYPES),
        "pbq_like_questions": sum(1 for q in questions.questions if q.get("question_type", "multiple_choice") in PBQ_LIKE_TYPES),
        "formal_objectives_total": sum(1 for meta in questions.OBJECTIVE_METADATA.values() if meta.get("formal")),
        "formal_objectives_covered": sum(1 for row in objective_rows if row["formal"]),
        "missing_formal_objectives": len(missing_formal),
    }

    return {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "totals": totals,
        "core_summary": core_summary,
        "missing_formal_objectives": [
            {
                "objective_id": objective_id,
                "objective_title": questions.OBJECTIVE_METADATA[objective_id]["title"],
            }
            for objective_id in missing_formal
        ],
        "thin_objectives": thin_objectives,
        "no_pbq_coverage": no_pbq_coverage,
        "no_interactive_coverage": no_interactive_coverage,
        "non_formal_objectives": non_formal_rows,
        "objectives": objective_rows,
    }


def build_markdown_table(rows):
    header = "| Objective ID | Title | Total | Standard | Interactive | PBQ-like | MC | MR | PBQ | Match | Terminal |\n"
    separator = "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|\n"
    lines = [header, separator]

    for row in rows:
        lines.append(
            "| {objective_id} | {objective_title} | {total_questions} | {standard_questions} | {interactive_questions} | {pbq_like_questions} | {multiple_choice_questions} | {multiple_response_questions} | {pbq_style_questions} | {pbq_match_questions} | {terminal_sim_questions} |\n".format(
                **row
            )
        )

    return "".join(lines)


def build_markdown_report(report_data):
    lines = [
        "# Objective Coverage Report\n\n",
        f"Generated: {report_data['generated_at_utc']}\n\n",
        "## Summary\n\n",
        f"- Total questions: {report_data['totals']['questions_total']}\n",
        f"- Explicitly tagged questions: {report_data['totals']['explicit_questions']}\n",
        f"- Interactive questions: {report_data['totals']['interactive_questions']}\n",
        f"- PBQ-like questions: {report_data['totals']['pbq_like_questions']}\n",
        f"- Formal objectives in metadata: {report_data['totals']['formal_objectives_total']}\n",
        f"- Formal objectives covered: {report_data['totals']['formal_objectives_covered']}\n",
        f"- Missing formal objectives: {report_data['totals']['missing_formal_objectives']}\n\n",
        "## Core Coverage\n\n",
        "| Core | Formal Covered | Formal Total | Missing | Questions | Standard | Interactive | PBQ-like |\n",
        "|---|---:|---:|---:|---:|---:|---:|---:|\n",
    ]

    for core in sorted(report_data["core_summary"], key=lambda core_name: CORE_SEQUENCE[core_name]):
        summary = report_data["core_summary"][core]
        lines.append(
            f"| {core} | {summary['formal_objectives_covered']} | {summary['formal_objectives_total']} | {len(summary['missing_formal_objectives'])} | {summary['questions_total']} | {summary['standard_questions']} | {summary['interactive_questions']} | {summary['pbq_like_questions']} |\n"
        )

    lines.append("\n## Thin Objectives (1-2 Questions)\n\n")
    if report_data["thin_objectives"]:
        for row in report_data["thin_objectives"]:
            lines.append(
                f"- `{row['objective_id']}` {row['objective_title']}: total={row['total_questions']}, interactive={row['interactive_questions']}, PBQ-like={row['pbq_like_questions']}\n"
            )
    else:
        lines.append("- None\n")

    lines.append("\n## Objectives Without PBQ-like Coverage\n\n")
    if report_data["no_pbq_coverage"]:
        for row in report_data["no_pbq_coverage"]:
            lines.append(
                f"- `{row['objective_id']}` {row['objective_title']}: total={row['total_questions']}, interactive={row['interactive_questions']}\n"
            )
    else:
        lines.append("- None\n")

    lines.append("\n## Objectives Without Interactive Coverage\n\n")
    if report_data["no_interactive_coverage"]:
        for row in report_data["no_interactive_coverage"]:
            lines.append(
                f"- `{row['objective_id']}` {row['objective_title']}: total={row['total_questions']}\n"
            )
    else:
        lines.append("- None\n")

    for core in sorted(report_data["core_summary"], key=lambda core_name: CORE_SEQUENCE[core_name]):
        core_rows = [
            row for row in report_data["objectives"] if row["core"] == core and row["formal"]
        ]
        lines.append(f"\n## {core} Objective Matrix\n\n")
        lines.append(build_markdown_table(core_rows))

    if report_data["non_formal_objectives"]:
        lines.append("\n## Non-formal Objective References\n\n")
        for row in report_data["non_formal_objectives"]:
            lines.append(
                f"- `{row['objective_id']}` {row['objective_title']}: total={row['total_questions']}\n"
            )

    return "".join(lines)


def write_outputs(output_dir):
    report_data = build_report_data()
    output_dir.mkdir(parents=True, exist_ok=True)

    markdown_path = output_dir / "objective_coverage_report.md"
    json_path = output_dir / "objective_coverage_report.json"

    markdown_path.write_text(build_markdown_report(report_data), encoding="utf-8")
    json_path.write_text(json.dumps(report_data, indent=2), encoding="utf-8")

    return markdown_path, json_path, report_data


def main():
    parser = argparse.ArgumentParser(description="Generate an objective-level coverage report for the A+ question bank.")
    parser.add_argument(
        "--output-dir",
        default=str(PROJECT_ROOT / "reports"),
        help="Directory to write report artifacts into.",
    )
    args = parser.parse_args()

    markdown_path, json_path, report_data = write_outputs(Path(args.output_dir))

    print(f"Wrote Markdown report: {markdown_path}")
    print(f"Wrote JSON report: {json_path}")
    print(
        "Summary: "
        f"{report_data['totals']['questions_total']} questions, "
        f"{report_data['totals']['formal_objectives_covered']}/{report_data['totals']['formal_objectives_total']} formal objectives covered, "
        f"{len(report_data['thin_objectives'])} thin objectives, "
        f"{len(report_data['no_pbq_coverage'])} objectives without PBQ-like coverage."
    )


if __name__ == "__main__":
    main()
