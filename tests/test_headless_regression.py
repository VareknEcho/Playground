import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

import main


class HeadlessRegressionTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory(prefix="aplus_headless_test_")

    def tearDown(self):
        self.temp_dir.cleanup()

    def create_isolated_headless_app(self):
        with mock.patch.object(
            main.QuizApp,
            "load_user_progress",
            lambda app: app.progress_store.default_user_progress(),
        ):
            app = main.QuizApp.create_headless()

        app.progress_store.user_progress_path = os.path.join(self.temp_dir.name, "user_progress.json")
        app.progress_store.legacy_user_progress_path = None
        app.user_progress = app.progress_store.default_user_progress()
        app.save_user_progress(app.user_progress)
        return app

    def mode_template(self, key):
        return next(item for item in main.MODE_TEMPLATES if item["key"] == key)

    def objective_metadata_map(self, app, core):
        metadata = {}
        for question in app.question_bank:
            if question.get("core") != core:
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

    def make_history_entry(self, app, metadata_map, timestamp, objective_specs):
        total_questions = 0
        total_points = 0.0
        objective_results = {}

        for objective_id, percentage, total in objective_specs:
            metadata = metadata_map[objective_id]
            points = round((percentage / 100.0) * total, 2)
            objective_results[metadata["objective"]] = {
                "objective_id": objective_id,
                "objective_title": metadata["objective_title"],
                "points": points,
                "total": total,
                "interactive": min(1, total),
                "pbq_like": 0,
                "percentage": percentage,
            }
            total_questions += total
            total_points += points

        return app.normalize_session_history_entry(
            {
                "timestamp": timestamp,
                "core": "Core 2",
                "series_code": main.TRACKS["Core 2"]["series_code"],
                "mode_key": "study",
                "mode_label": self.mode_template("study")["label"],
                "question_count": total_questions,
                "score_percentage": round((total_points / total_questions) * 100) if total_questions else 0,
                "objective_results": objective_results,
            }
        )

    def test_prepare_session_selection_returns_blueprint_aligned_headless_session(self):
        app = self.create_isolated_headless_app()
        track = main.TRACKS["Core 2"]
        mode = self.mode_template("drill")

        available_count, resolved_mode, blueprint, session_questions = app.prepare_session_selection(track, mode)

        self.assertGreater(available_count, 0)
        self.assertEqual(resolved_mode["key"], "drill")
        self.assertEqual(len(session_questions), resolved_mode["count"])
        self.assertEqual(sum(blueprint.values()), len(session_questions))
        self.assertTrue(all(question.get("core") == track["core"] for question in session_questions))
        self.assertTrue(app.selection_history)
        self.assertEqual(app.selection_history[-1]["mode_key"], "drill")
        self.assertEqual(
            app.selection_history[-1]["questions"],
            {question["question"] for question in session_questions},
        )

    def test_update_user_progress_round_trips_session_history_in_isolated_file(self):
        app = self.create_isolated_headless_app()
        track = main.TRACKS["Core 1"]
        mode = self.mode_template("drill")
        _available, resolved_mode, blueprint, session_questions = app.prepare_session_selection(track, mode)

        app.current_track = track
        app.current_mode = resolved_mode
        app.session_blueprint = blueprint
        app.session_questions = session_questions
        app.flagged_questions = set()
        app.responses = []
        for index, _question in enumerate(session_questions):
            app.responses.append(
                {
                    "selected": None,
                    "correct": index % 2 == 0,
                    "points": 1.0 if index % 2 == 0 else 0.0,
                }
            )

        app.update_user_progress_from_session()
        reloaded = app.load_user_progress()

        self.assertEqual(reloaded["sessions_completed"], 1)
        self.assertEqual(len(reloaded["session_history"]), 1)
        self.assertEqual(reloaded["session_history"][0]["question_count"], len(session_questions))
        self.assertIsNotNone(reloaded["last_updated"])
        self.assertIsNotNone(app.last_session_record)
        self.assertEqual(
            sum(entry["attempted"] for entry in reloaded["objectives"].values()),
            len(session_questions),
        )

    def test_normalize_user_progress_preserves_unknown_fields(self):
        app = self.create_isolated_headless_app()
        normalized = app.normalize_user_progress(
            {
                "version": 99,
                "sessions_completed": 3,
                "last_updated": "2026-03-30T12:00:00Z",
                "custom_flag": {"enabled": True},
                "objectives": {
                    "Custom Objective": {
                        "attempted": 2,
                        "correct": 1,
                        "incorrect": 1,
                        "last_updated": "2026-03-30T12:00:00Z",
                        "streak": 4,
                    }
                },
                "session_history": [
                    {
                        "timestamp": "2026-03-30T12:00:00Z",
                        "core": "Core 2",
                        "series_code": "220-1202",
                        "mode_key": "study",
                        "mode_label": "Study Session",
                        "question_count": 2,
                        "score_percentage": 50,
                        "note": "seeded",
                        "objective_results": {
                            "Custom Objective": {
                                "objective_id": "220-1202 X.X",
                                "objective_title": "Custom Objective",
                                "points": 1,
                                "total": 2,
                                "interactive": 1,
                                "pbq_like": 0,
                                "percentage": 50,
                                "confidence_hint": "watch",
                            }
                        },
                    }
                ],
            }
        )

        self.assertEqual(normalized["custom_flag"], {"enabled": True})
        self.assertEqual(normalized["objectives"]["Custom Objective"]["streak"], 4)
        self.assertEqual(normalized["session_history"][0]["note"], "seeded")
        self.assertEqual(
            normalized["session_history"][0]["objective_results"]["Custom Objective"]["confidence_hint"],
            "watch",
        )

    def test_normalize_session_history_entry_derives_core_from_series_code(self):
        app = self.create_isolated_headless_app()

        normalized = app.normalize_session_history_entry(
            {
                "timestamp": "2026-03-30T12:00:00Z",
                "core": None,
                "series_code": " 220-1202 ",
                "mode_key": "study",
                "mode_label": " Study Session ",
                "question_count": 5,
                "score_percentage": 80,
                "objective_results": {},
            }
        )

        self.assertEqual(normalized["core"], "Core 2")
        self.assertEqual(normalized["series_code"], "220-1202")
        self.assertEqual(normalized["mode_label"], "Study Session")

    def test_reporting_keeps_low_confidence_objectives_out_of_recommended_focus(self):
        app = self.create_isolated_headless_app()
        metadata = self.objective_metadata_map(app, "Core 2")
        weak_high_confidence = metadata["220-1202 3.1"]["objective"]
        weak_low_confidence = metadata["220-1202 2.8"]["objective"]
        strong_high_confidence = metadata["220-1202 2.1"]["objective"]

        base_time = datetime(2026, 3, 1, 15, 0, tzinfo=timezone.utc)
        history = []
        for index, specs in enumerate(
            [
                [("220-1202 3.1", 50, 2), ("220-1202 2.8", 0, 1), ("220-1202 2.1", 100, 2)],
                [("220-1202 3.1", 50, 2), ("220-1202 2.8", 0, 1), ("220-1202 2.1", 100, 2)],
                [("220-1202 3.1", 0, 2), ("220-1202 2.1", 100, 2)],
                [("220-1202 3.1", 0, 2), ("220-1202 2.1", 100, 2)],
            ]
        ):
            timestamp = (base_time + timedelta(days=index)).replace(microsecond=0).isoformat().replace("+00:00", "Z")
            history.append(self.make_history_entry(app, metadata, timestamp, specs))

        seeded_progress = app.normalize_user_progress(
            {
                "version": 2,
                "sessions_completed": len(history),
                "last_updated": history[-1]["timestamp"],
                "objectives": {
                    weak_high_confidence: {"attempted": 8, "correct": 2, "incorrect": 6, "last_updated": history[-1]["timestamp"]},
                    weak_low_confidence: {"attempted": 2, "correct": 0, "incorrect": 2, "last_updated": history[1]["timestamp"]},
                    strong_high_confidence: {"attempted": 8, "correct": 8, "incorrect": 0, "last_updated": history[-1]["timestamp"]},
                },
                "session_history": history,
            }
        )
        app.user_progress = seeded_progress

        recommended_focus = app.build_recommended_focus_rows("Core 2")
        needs_more_reps = app.build_needs_more_reps_rows("Core 2")
        readiness_summary = app.build_core_readiness_summary("Core 2")

        recommended_ids = {row["objective_id"] for row in recommended_focus}
        needs_reps_ids = {row["objective_id"] for row in needs_more_reps}

        self.assertTrue(recommended_focus)
        self.assertEqual(recommended_focus[0]["objective_id"], "220-1202 3.1")
        self.assertIn("220-1202 3.1", recommended_ids)
        self.assertNotIn("220-1202 2.8", recommended_ids)
        self.assertIn("220-1202 2.8", needs_reps_ids)
        self.assertIn("Core 2 readiness:", readiness_summary)

    def test_build_completed_session_record_counts_interactive_and_pbq_like_items(self):
        app = self.create_isolated_headless_app()
        track = main.TRACKS["Core 2"]
        mode = self.mode_template("study")
        multiple_choice = next(
            question
            for question in app.question_bank
            if question.get("core") == "Core 2" and question.get("question_type", "multiple_choice") == "multiple_choice"
        )
        pbq_like = next(
            question
            for question in app.question_bank
            if question.get("core") == "Core 2" and question.get("question_type") in main.PBQ_LIKE_TYPES
        )

        app.current_track = track
        app.current_mode = mode
        app.session_questions = [multiple_choice, pbq_like]
        app.responses = [
            {"selected": None, "correct": True, "points": 1.0},
            {"selected": None, "correct": False, "points": 0.5},
        ]

        record = app.build_completed_session_record(timestamp="2026-03-30T12:00:00Z")

        self.assertEqual(record["question_count"], 2)
        self.assertEqual(record["interactive_count"], 1)
        self.assertEqual(record["interactive_percentage"], 50)
        self.assertEqual(record["pbq_like_count"], 1)
        self.assertEqual(record["pbq_like_percentage"], 50)
        self.assertEqual(record["score_percentage"], 75)

    def test_build_completed_session_record_weights_objective_mastery_by_question_totals(self):
        app = self.create_isolated_headless_app()
        track = main.TRACKS["Core 2"]
        mode = self.mode_template("study")

        questions_by_objective = {}
        for question in app.question_bank:
            if question.get("core") != "Core 2":
                continue
            questions_by_objective.setdefault(question.get("objective"), []).append(question)

        primary_questions = next(items for items in questions_by_objective.values() if len(items) >= 2)
        secondary_question = next(
            items[0]
            for objective, items in questions_by_objective.items()
            if objective != primary_questions[0].get("objective")
        )

        app.current_track = track
        app.current_mode = mode
        app.session_questions = [primary_questions[0], primary_questions[1], secondary_question]
        app.responses = [
            {"selected": None, "correct": True, "points": 1.0},
            {"selected": None, "correct": True, "points": 1.0},
            {"selected": None, "correct": False, "points": 0.0},
        ]

        record = app.build_completed_session_record(timestamp="2026-03-30T12:00:00Z")

        self.assertEqual(record["score_percentage"], 67)
        self.assertEqual(record["objective_mastery_percentage"], 67)


if __name__ == "__main__":
    unittest.main()
