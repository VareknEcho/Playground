from datetime import datetime, timezone
import json
import os
import tempfile


APP_NAME = "APlusTrainer"
LEGACY_USER_PROGRESS_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "user_progress.json")


def resolve_user_progress_path():
    appdata = os.getenv("APPDATA")
    if appdata:
        return os.path.join(appdata, APP_NAME, "user_progress.json")
    localappdata = os.getenv("LOCALAPPDATA")
    if localappdata:
        return os.path.join(localappdata, APP_NAME, "user_progress.json")
    return os.path.join(os.path.expanduser("~"), f".{APP_NAME.lower()}", "user_progress.json")


USER_PROGRESS_PATH = resolve_user_progress_path()


class ProgressStore:
    def __init__(
        self,
        tracks,
        mode_templates,
        session_history_limit,
        user_progress_path=USER_PROGRESS_PATH,
        legacy_user_progress_path=LEGACY_USER_PROGRESS_PATH,
    ):
        self.tracks = tracks
        self.mode_templates = mode_templates
        self.session_history_limit = session_history_limit
        self.user_progress_path = user_progress_path
        self.legacy_user_progress_path = legacy_user_progress_path

    def default_user_progress(self):
        return {
            "version": 2,
            "sessions_completed": 0,
            "last_updated": None,
            "objectives": {},
            "session_history": [],
        }

    def safe_progress_int(self, value):
        try:
            return max(0, int(value))
        except (TypeError, ValueError):
            return 0

    def safe_progress_float(self, value):
        try:
            return max(0.0, float(value))
        except (TypeError, ValueError):
            return 0.0

    def normalize_percentage(self, value):
        return max(0, min(100, round(self.safe_progress_float(value))))

    def normalize_user_progress_entry(self, entry):
        entry = entry if isinstance(entry, dict) else {}
        extras = {
            key: value
            for key, value in entry.items()
            if key not in {"attempted", "correct", "incorrect", "last_updated"}
        }
        correct = self.safe_progress_int(entry.get("correct", 0))
        incorrect = self.safe_progress_int(entry.get("incorrect", 0))
        attempted = self.safe_progress_int(entry.get("attempted", correct + incorrect))
        attempted = max(attempted, correct + incorrect)
        last_updated = entry.get("last_updated")
        if not isinstance(last_updated, str):
            last_updated = None
        return {
            **extras,
            "attempted": attempted,
            "correct": correct,
            "incorrect": incorrect,
            "last_updated": last_updated,
        }

    def normalize_session_history_objective_entry(self, objective, entry):
        entry = entry if isinstance(entry, dict) else {}
        extras = {
            key: value
            for key, value in entry.items()
            if key not in {"objective_id", "objective_title", "points", "total", "interactive", "pbq_like", "percentage"}
        }
        total = self.safe_progress_int(entry.get("total", 0))
        interactive = min(total, self.safe_progress_int(entry.get("interactive", 0)))
        pbq_like = min(total, self.safe_progress_int(entry.get("pbq_like", 0)))
        points = min(float(total), self.safe_progress_float(entry.get("points", 0.0)))
        percentage = self.normalize_percentage(
            entry.get("percentage", round((points / total) * 100) if total else 0)
        )
        objective_id = entry.get("objective_id", objective)
        if not isinstance(objective_id, str) or not objective_id.strip():
            objective_id = objective
        objective_title = entry.get("objective_title", objective)
        if not isinstance(objective_title, str) or not objective_title.strip():
            objective_title = objective
        return {
            **extras,
            "objective_id": objective_id,
            "objective_title": objective_title,
            "points": round(points, 2),
            "total": total,
            "interactive": interactive,
            "pbq_like": pbq_like,
            "percentage": percentage,
        }

    def normalize_session_history_entry(self, entry):
        entry = entry if isinstance(entry, dict) else {}
        extras = {
            key: value
            for key, value in entry.items()
            if key
            not in {
                "timestamp",
                "core",
                "series_code",
                "mode_key",
                "mode_label",
                "question_count",
                "score_percentage",
                "percentage",
                "objective_mastery_percentage",
                "interactive_count",
                "interactive_percentage",
                "pbq_like_count",
                "pbq_like_percentage",
                "objective_results",
            }
        }
        timestamp = entry.get("timestamp")
        if not isinstance(timestamp, str):
            timestamp = None
        series_code = entry.get("series_code")
        if not isinstance(series_code, str) or not series_code.strip():
            series_code = None
        else:
            series_code = series_code.strip()
        core = entry.get("core")
        if core not in self.tracks:
            if series_code:
                core = next(
                    (
                        track_name
                        for track_name, metadata in self.tracks.items()
                        if metadata.get("series_code") == series_code
                    ),
                    None,
                )
            else:
                core = None
        if series_code is None and core is not None:
            series_code = self.tracks.get(core, {}).get("series_code")
        mode_key = entry.get("mode_key")
        if not isinstance(mode_key, str) or not mode_key.strip():
            mode_key = None
        else:
            mode_key = mode_key.strip()
        mode_label = entry.get("mode_label")
        if not isinstance(mode_label, str) or not mode_label.strip():
            mode_label = next((mode["label"] for mode in self.mode_templates if mode["key"] == mode_key), mode_key)
        else:
            mode_label = mode_label.strip()
        question_count = self.safe_progress_int(entry.get("question_count", 0))
        score_percentage = self.normalize_percentage(
            entry.get("score_percentage", entry.get("percentage", 0))
        )
        interactive_count = self.safe_progress_int(entry.get("interactive_count", 0))
        interactive_percentage = self.normalize_percentage(entry.get("interactive_percentage", 0))
        pbq_like_count = self.safe_progress_int(entry.get("pbq_like_count", 0))
        pbq_like_percentage = self.normalize_percentage(entry.get("pbq_like_percentage", 0))

        objective_results = {}
        raw_objective_results = entry.get("objective_results", {})
        if isinstance(raw_objective_results, dict):
            for objective, result in raw_objective_results.items():
                if not isinstance(objective, str) or not objective.strip():
                    continue
                objective_results[objective] = self.normalize_session_history_objective_entry(objective, result)

        weighted_objective_total = sum(result["total"] for result in objective_results.values())
        weighted_objective_points = sum(result["points"] for result in objective_results.values())
        objective_mastery_percentage = self.normalize_percentage(
            entry.get(
                "objective_mastery_percentage",
                round((weighted_objective_points / weighted_objective_total) * 100)
                if weighted_objective_total
                else score_percentage,
            )
        )

        return {
            **extras,
            "timestamp": timestamp,
            "core": core,
            "series_code": series_code,
            "mode_key": mode_key,
            "mode_label": mode_label,
            "question_count": question_count,
            "score_percentage": score_percentage,
            "objective_mastery_percentage": objective_mastery_percentage,
            "interactive_count": interactive_count,
            "interactive_percentage": interactive_percentage,
            "pbq_like_count": pbq_like_count,
            "pbq_like_percentage": pbq_like_percentage,
            "objective_results": objective_results,
        }

    def normalize_user_progress(self, data):
        base = self.default_user_progress()
        data = data if isinstance(data, dict) else {}
        extras = {
            key: value
            for key, value in data.items()
            if key not in {"version", "sessions_completed", "last_updated", "objectives", "session_history"}
        }
        objectives = data.get("objectives", {})
        normalized_objectives = {}
        if isinstance(objectives, dict):
            for objective, entry in objectives.items():
                if not isinstance(objective, str) or not objective.strip():
                    continue
                normalized_objectives[objective] = self.normalize_user_progress_entry(entry)
        last_updated = data.get("last_updated")
        if not isinstance(last_updated, str):
            last_updated = None
        session_history = []
        raw_session_history = data.get("session_history", [])
        if isinstance(raw_session_history, list):
            for entry in raw_session_history[-self.session_history_limit:]:
                session_history.append(self.normalize_session_history_entry(entry))
        base.update(extras)
        base.update(
            {
                "version": 2,
                "sessions_completed": self.safe_progress_int(data.get("sessions_completed", 0)),
                "last_updated": last_updated,
                "objectives": normalized_objectives,
                "session_history": session_history,
            }
        )
        return base

    def current_progress_timestamp(self):
        return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")

    def save_user_progress(self, progress):
        progress_to_save = self.normalize_user_progress(progress)
        directory = os.path.dirname(self.user_progress_path)
        os.makedirs(directory, exist_ok=True)
        file_descriptor, temp_path = tempfile.mkstemp(
            prefix="user_progress_",
            suffix=".tmp",
            dir=directory,
            text=True,
        )
        try:
            with os.fdopen(file_descriptor, "w", encoding="utf-8") as handle:
                json.dump(progress_to_save, handle, indent=2, sort_keys=True)
                handle.write("\n")
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp_path, self.user_progress_path)
        finally:
            if os.path.exists(temp_path):
                os.remove(temp_path)
        return progress_to_save

    def load_legacy_user_progress(self):
        if not self.legacy_user_progress_path or os.path.abspath(self.legacy_user_progress_path) == os.path.abspath(self.user_progress_path):
            return None
        if not os.path.exists(self.legacy_user_progress_path):
            return None
        try:
            with open(self.legacy_user_progress_path, "r", encoding="utf-8") as handle:
                loaded = json.load(handle)
        except (OSError, json.JSONDecodeError, TypeError, ValueError):
            return None
        progress = self.normalize_user_progress(loaded)
        return self.save_user_progress(progress)

    def load_user_progress(self):
        if not os.path.exists(self.user_progress_path):
            migrated_progress = self.load_legacy_user_progress()
            if migrated_progress is not None:
                return migrated_progress
            progress = self.default_user_progress()
            return self.save_user_progress(progress)
        try:
            with open(self.user_progress_path, "r", encoding="utf-8") as handle:
                loaded = json.load(handle)
        except (OSError, json.JSONDecodeError, TypeError, ValueError):
            progress = self.default_user_progress()
            return self.save_user_progress(progress)
        return self.normalize_user_progress(loaded)
