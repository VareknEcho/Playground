from datetime import datetime, timezone


class ReportingEngine:
    def __init__(self, progress_store, tracks, practice_passing_percent, session_trend_window, trend_flat_margin):
        self.progress_store = progress_store
        self.tracks = tracks
        self.practice_passing_percent = practice_passing_percent
        self.session_trend_window = session_trend_window
        self.trend_flat_margin = trend_flat_margin

    def objective_readiness_label(self, percentage):
        if percentage >= 80:
            return "Strong"
        if percentage >= 60:
            return "Needs Review"
        return "Weak"

    def readiness_band(self, percentage):
        if percentage >= 85:
            return "Strongly Ready"
        if percentage >= self.practice_passing_percent:
            return "Likely Ready"
        if percentage >= 60:
            return "Borderline"
        return "Not Ready"

    def average_percentages(self, values):
        if not values:
            return None
        return round(sum(values) / len(values), 1)

    def build_trend_summary(self, values, window=None):
        if window is None:
            window = self.session_trend_window
        cleaned = [self.progress_store.safe_progress_float(value) for value in values]
        if not cleaned:
            return {
                "current": None,
                "rolling_average": None,
                "delta": None,
                "trend_label": "No history",
                "samples": 0,
            }

        current = round(cleaned[-1], 1)
        rolling_average = self.average_percentages(cleaned[-window:])
        if len(cleaned) == 1:
            return {
                "current": current,
                "rolling_average": rolling_average,
                "delta": None,
                "trend_label": "Limited history",
                "samples": 1,
            }

        recent = cleaned[-window:]
        prior = cleaned[-(window * 2):-window]
        if not prior:
            recent = [cleaned[-1]]
            prior = cleaned[:-1]

        recent_average = self.average_percentages(recent)
        prior_average = self.average_percentages(prior)
        delta = round(recent_average - prior_average, 1) if prior_average is not None else None

        if delta is None:
            trend_label = "Limited history"
        elif delta >= self.trend_flat_margin:
            trend_label = "Improving"
        elif delta <= -self.trend_flat_margin:
            trend_label = "Declining"
        else:
            trend_label = "Flat"

        return {
            "current": current,
            "rolling_average": rolling_average,
            "delta": delta,
            "trend_label": trend_label,
            "samples": len(cleaned),
        }

    def format_percentage_value(self, value):
        if value is None:
            return "n/a"
        if abs(value - round(value)) < 0.05:
            return f"{int(round(value))}%"
        return f"{value:.1f}%"

    def format_trend_delta(self, delta):
        if delta is None:
            return "n/a"
        return f"{delta:+.1f}"

    def trend_confidence_label(self, samples):
        if samples >= self.session_trend_window:
            return "High confidence"
        if samples >= 3:
            return "Medium confidence"
        if samples >= 1:
            return "Low confidence"
        return "No confidence"

    def readiness_metric_explanation(self, metric):
        if metric["samples"] <= 0:
            return "No recent session history yet for this core."

        if metric["band"] == "Strongly Ready":
            explanation = "Recent rolling performance is comfortably above the practice threshold."
        elif metric["band"] == "Likely Ready":
            explanation = "Recent rolling performance is above the practice threshold, but still has some variance."
        elif metric["band"] == "Borderline":
            explanation = "Recent rolling performance is below the practice threshold and needs steadier reps."
        else:
            explanation = "Recent rolling performance is well below the practice threshold."

        if metric["trend_label"] == "Improving":
            explanation += " The recent trend is moving up."
        elif metric["trend_label"] == "Declining":
            explanation += " The recent trend is slipping."
        elif metric["trend_label"] == "Flat":
            explanation += " The recent trend is mostly flat."
        elif metric["trend_label"] == "Limited history":
            explanation += " This signal is still based on limited history."

        if metric["samples"] < 3:
            explanation += " Confidence is still low because there are too few sessions."

        return explanation

    def progress_history_for_core(self, progress, core, limit=None):
        history = [entry for entry in progress.get("session_history", []) if entry.get("core") == core]
        if limit is None:
            return history
        return history[-limit:]

    def build_readiness_snapshot(self, progress, core):
        history = self.progress_history_for_core(progress, core)
        metric_specs = [
            ("Overall score", "score_percentage", "question_count"),
            ("Objective mastery", "objective_mastery_percentage", "question_count"),
            ("Interactive items", "interactive_percentage", "interactive_count"),
            ("PBQ-like items", "pbq_like_percentage", "pbq_like_count"),
        ]

        snapshot = []
        for label, value_key, count_key in metric_specs:
            values = [
                entry.get(value_key, 0)
                for entry in history
                if self.progress_store.safe_progress_int(entry.get(count_key, 0)) > 0
            ]
            trend = self.build_trend_summary(values)
            reference_value = trend["rolling_average"] if trend["rolling_average"] is not None else trend["current"]
            snapshot.append(
                {
                    "label": label,
                    "band": self.readiness_band(reference_value or 0) if reference_value is not None else "Not Ready",
                    "window": min(trend["samples"], self.session_trend_window),
                    **trend,
                }
            )
        return snapshot

    def build_core_readiness_summary(self, progress, metadata_lookup, core):
        snapshot = {row["label"]: row for row in self.build_readiness_snapshot(progress, core)}
        overall = snapshot.get("Overall score")
        mastery = snapshot.get("Objective mastery")
        interactive = snapshot.get("Interactive items")
        pbq_like = snapshot.get("PBQ-like items")

        if overall is None or overall["samples"] <= 0:
            return f"{core} readiness: not enough history yet. Complete a few sessions to stabilize the trend signals."

        sentences = [
            f"{core} readiness: {overall['band']}. Rolling score is {self.format_percentage_value(overall['rolling_average'])}."
        ]

        if mastery and mastery["rolling_average"] is not None and overall["rolling_average"] is not None:
            if mastery["rolling_average"] + 5 < overall["rolling_average"]:
                sentences.append("Objective breadth is lagging the raw score, so coverage is still uneven.")
            elif mastery["rolling_average"] >= overall["rolling_average"]:
                sentences.append("Objective coverage is keeping pace with the overall score.")

        if pbq_like and overall["rolling_average"] is not None and pbq_like["rolling_average"] is not None:
            if pbq_like["rolling_average"] + 5 < overall["rolling_average"]:
                sentences.append("PBQ-like performance is trailing standard questions.")
            elif pbq_like["rolling_average"] >= overall["rolling_average"]:
                sentences.append("PBQ-like performance is holding up well.")

        if interactive and overall["rolling_average"] is not None and interactive["rolling_average"] is not None:
            if interactive["rolling_average"] + 5 < overall["rolling_average"]:
                sentences.append("Interactive items still need more consistency.")

        if overall["trend_label"] == "Improving":
            sentences.append("Recent sessions are moving in the right direction.")
        elif overall["trend_label"] == "Declining":
            sentences.append("Recent sessions are trending down and should be corrected quickly.")
        elif overall["samples"] < 3:
            sentences.append("The signal is still low confidence because the sample is thin.")

        return " ".join(sentences)

    def build_objective_trend_rows(self, progress, metadata_lookup, core):
        history = self.progress_history_for_core(progress, core)
        objective_values = {}

        for session in history:
            for objective, result in session.get("objective_results", {}).items():
                objective_values.setdefault(objective, []).append(result.get("percentage", 0))

        rows = []
        for objective, values in objective_values.items():
            metadata = metadata_lookup.get(
                objective,
                {
                    "objective_id": objective,
                    "objective_title": objective,
                    "core": core,
                },
            )
            trend = self.build_trend_summary(values)
            reference_value = trend["rolling_average"] if trend["rolling_average"] is not None else trend["current"]
            rows.append(
                {
                    **metadata,
                    "objective": objective,
                    "readiness_band": self.readiness_band(reference_value or 0) if reference_value is not None else "Not Ready",
                    **trend,
                }
            )
        return rows

    def build_objective_progress_rows(self, progress, metadata_lookup, core, minimum_attempts=1):
        objectives = progress.get("objectives", {}) or {}
        rows = []
        for objective, entry in objectives.items():
            metadata = metadata_lookup.get(objective)
            if metadata is None:
                continue
            attempted = self.progress_store.safe_progress_int(entry.get("attempted", 0))
            correct = self.progress_store.safe_progress_int(entry.get("correct", 0))
            incorrect = self.progress_store.safe_progress_int(entry.get("incorrect", 0))
            if attempted < minimum_attempts:
                continue
            accuracy = round((correct / attempted) * 100) if attempted else 0
            rows.append(
                {
                    **metadata,
                    "objective": objective,
                    "attempted": attempted,
                    "correct": correct,
                    "incorrect": incorrect,
                    "accuracy": accuracy,
                    "readiness": self.objective_readiness_label(accuracy),
                }
            )
        return rows

    def build_objective_insight_rows(self, progress, metadata_lookup, core):
        trend_lookup = {row["objective"]: row for row in self.build_objective_trend_rows(progress, metadata_lookup, core)}
        progress_lookup = {
            row["objective"]: row
            for row in self.build_objective_progress_rows(progress, metadata_lookup, core, minimum_attempts=1)
        }
        insight_rows = []

        for objective in sorted(set(trend_lookup) | set(progress_lookup)):
            trend = trend_lookup.get(objective, {})
            objective_progress = progress_lookup.get(objective, {})
            samples = self.progress_store.safe_progress_int(trend.get("samples", 0))
            attempts = self.progress_store.safe_progress_int(objective_progress.get("attempted", 0))
            rolling_average = trend.get("rolling_average")
            current = trend.get("current")
            readiness_band = trend.get("readiness_band")
            if readiness_band is None:
                reference = objective_progress.get("accuracy", 0)
                readiness_band = self.readiness_band(reference)

            row = {
                "objective": objective,
                "objective_id": trend.get("objective_id", objective_progress.get("objective_id", objective)),
                "objective_title": trend.get("objective_title", objective_progress.get("objective_title", objective)),
                "attempted": attempts,
                "accuracy": objective_progress.get("accuracy"),
                "samples": samples,
                "current": current,
                "rolling_average": rolling_average,
                "delta": trend.get("delta"),
                "trend_label": trend.get("trend_label", "No history"),
                "readiness_band": readiness_band,
                "confidence_label": self.trend_confidence_label(samples),
            }

            if samples < 3 or attempts < 3:
                next_step = "Needs more reps before the signal is trustworthy."
            elif row["trend_label"] == "Declining":
                next_step = "Recent performance is slipping."
            elif rolling_average is not None and rolling_average < 60:
                next_step = "Recent accuracy is still weak."
            elif rolling_average is not None and rolling_average < self.practice_passing_percent:
                next_step = "Recent accuracy is below the practice threshold."
            elif row["trend_label"] == "Improving":
                next_step = "Recent sessions are trending up."
            else:
                next_step = "Maintain with occasional review."
            row["next_step"] = next_step
            insight_rows.append(row)

        return insight_rows

    def objective_has_established_confidence(self, row):
        return self.progress_store.safe_progress_int(row.get("samples", 0)) >= 3 and self.progress_store.safe_progress_int(row.get("attempted", 0)) >= 3

    def build_recommended_focus_rows(self, progress, metadata_lookup, core, limit=5):
        rows = [
            row
            for row in self.build_objective_insight_rows(progress, metadata_lookup, core)
            if self.objective_has_established_confidence(row)
        ]
        return sorted(
            rows,
            key=lambda item: (
                {"Not Ready": 0, "Borderline": 1, "Likely Ready": 2, "Strongly Ready": 3}.get(item["readiness_band"], 4),
                0 if item["trend_label"] == "Declining" else 1,
                item["rolling_average"] if item["rolling_average"] is not None else 101,
                -item["attempted"],
                item["objective_id"],
            ),
        )[:limit]

    def build_most_improved_rows(self, progress, metadata_lookup, core, limit=5):
        rows = [
            row
            for row in self.build_objective_insight_rows(progress, metadata_lookup, core)
            if row["delta"] is not None and row["delta"] > 0 and self.objective_has_established_confidence(row)
        ]
        return sorted(
            rows,
            key=lambda item: (
                -item["delta"],
                item["rolling_average"] if item["rolling_average"] is not None else -1,
                -item["attempted"],
                item["objective_id"],
            ),
        )[:limit]

    def build_needs_more_reps_rows(self, progress, metadata_lookup, core, limit=5):
        rows = [
            row
            for row in self.build_objective_insight_rows(progress, metadata_lookup, core)
            if not self.objective_has_established_confidence(row)
        ]
        return sorted(
            rows,
            key=lambda item: (
                max(item["samples"], item["attempted"]),
                item["rolling_average"] if item["rolling_average"] is not None else 101,
                item["objective_id"],
            ),
        )[:limit]

    def format_progress_timestamp(self, timestamp):
        if not isinstance(timestamp, str) or not timestamp:
            return "Unknown date"
        try:
            parsed = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
        except ValueError:
            return timestamp
        return parsed.astimezone(timezone.utc).strftime("%Y-%m-%d")

    def build_weakest_accuracy_rows(self, progress, metadata_lookup, core, limit=5):
        rows = self.build_objective_progress_rows(progress, metadata_lookup, core, minimum_attempts=1)
        return sorted(
            rows,
            key=lambda item: (item["accuracy"], -item["attempted"], item["objective_id"]),
        )[:limit]

    def build_core_progress_overview(self, progress, metadata_lookup, core):
        history = self.progress_history_for_core(progress, core)
        snapshot = {row["label"]: row for row in self.build_readiness_snapshot(progress, core)}
        overall = snapshot.get("Overall score")
        progress_rows = self.build_objective_progress_rows(progress, metadata_lookup, core, minimum_attempts=1)
        attempted_total = sum(row["attempted"] for row in progress_rows)
        correct_total = sum(row["correct"] for row in progress_rows)
        aggregate_accuracy = round((correct_total / attempted_total) * 100) if attempted_total else None
        latest = history[-1] if history else None
        weakest = self.build_weakest_accuracy_rows(progress, metadata_lookup, core, limit=1)
        return {
            "history_count": len(history),
            "latest_session": latest,
            "overall": overall,
            "aggregate_accuracy": aggregate_accuracy,
            "attempted_total": attempted_total,
            "weakest_objective": weakest[0] if weakest else None,
        }
