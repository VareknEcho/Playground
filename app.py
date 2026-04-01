import tkinter as tk
from tkinter import messagebox, ttk

from persistence import LEGACY_USER_PROGRESS_PATH, ProgressStore, USER_PROGRESS_PATH
from question_validation import assert_valid_question_bank
from reporting import ReportingEngine
from selection import SelectionEngine
from terminal_sim import TerminalSimEngine
from ui_exam import ExamUI
from ui_progress import ProgressUI
from ui_results import ResultsUI
import questions


PRACTICE_PASSING_PERCENT = 75
CURRENT_SERIES_NOTE = (
    "Current English A+ exam series: V15 (220-1201 and 220-1202), launched on March 25, 2025. "
    "The prior English V14 exams (220-1101 and 220-1102) retired on September 25, 2025."
)
PBQ_PLACEHOLDER = "-- Select --"
WEAKNESS_BLUEPRINT_BIAS = 0.75
DEFAULT_WEAKNESS_QUESTION_BIAS = 2.0
MAX_DOMAIN_WEIGHT_BOOST = 1.75
SESSION_HISTORY_LIMIT = 30
SESSION_TREND_WINDOW = 5
TREND_FLAT_MARGIN = 3.0
PBQ_LIKE_TYPES = {"pbq_style", "pbq_match", "terminal_sim"}
DIFFICULTY_BASE_WEIGHTS = {"easy": 1.0, "medium": 1.15, "hard": 1.3}
MODE_WEAKNESS_BLUEPRINT_BIAS = {
    "drill": 1.25,
    "study": 0.6,
    "mock": WEAKNESS_BLUEPRINT_BIAS,
}
MODE_DIFFICULTY_WEIGHTS = {
    "drill": {"easy": 1.4, "medium": 1.75, "hard": 0.1},
    "study": {"easy": 0.95, "medium": 1.75, "hard": 0.24},
    "mock": {"easy": 1.2, "medium": 1.6, "hard": 0.35},
}
MODE_STYLE_WEIGHTS = {
    "drill": {"scenario": 1.2, "recall": 0.75},
    "study": {"scenario": 1.0, "recall": 1.0},
    "mock": {"scenario": 1.0, "recall": 1.0},
}
MODE_WEAKNESS_QUESTION_BIAS = {
    "drill": 3.15,
    "study": 1.35,
    "mock": 0.45,
}
MODE_MASTERY_BLEND = {
    "drill": 0.9,
    "study": 0.5,
    "mock": 0.35,
}
MASTERY_DIFFICULTY_WEIGHTS = {
    "unknown": {"easy": 1.0, "medium": 1.05, "hard": 1.0},
    "weak": {"easy": 1.15, "medium": 1.05, "hard": 0.85},
    "developing": {"easy": 1.0, "medium": 1.1, "hard": 1.0},
    "strong": {"easy": 0.85, "medium": 1.05, "hard": 1.2},
}
MOCK_RECENT_HISTORY_WINDOW = 3
MOCK_RECENT_QUESTION_PENALTY = 0.45

TRACKS = {
    "Core 1": {
        "core": "Core 1",
        "series_code": "220-1201",
        "label": "Core 1 Exam",
        "official_time_limit": 90,
        "official_max_questions": 90,
        "official_pass_score": 675,
        "description": "Hardware-facing exam with device setup, networking, cloud, and hardware troubleshooting focus.",
        "weights": {
            "Mobile Devices": 13,
            "Networking": 23,
            "Hardware": 25,
            "Virtualization and Cloud": 11,
            "Hardware and Network Troubleshooting": 28,
        },
    },
    "Core 2": {
        "core": "Core 2",
        "series_code": "220-1202",
        "label": "Core 2 Exam",
        "official_time_limit": 90,
        "official_max_questions": 90,
        "official_pass_score": 700,
        "description": "OS, security, software troubleshooting, and operational procedure coverage.",
        "weights": {
            "Operating Systems": 28,
            "Security": 28,
            "Software Troubleshooting": 23,
            "Operational Procedures": 21,
        },
    },
}

MODE_TEMPLATES = [
    {
        "key": "drill",
        "label": "Quick Drill",
        "count": 12,
        "minutes": 20,
        "description": "Short review block with weighted domain sampling.",
    },
    {
        "key": "study",
        "label": "Study Session",
        "count": 25,
        "minutes": 45,
        "description": "Mid-length practice set that exposes weak domains without full mock duration.",
    },
    {
        "key": "mock",
        "label": "Mock Exam",
        "count": 90,
        "minutes": 90,
        "description": "Closest local approximation to a real timed exam. Question count is capped by the bank.",
    },
]


class QuizApp:
    def __init__(self, root):
        self.root = root
        self.root.title("CompTIA A+ Exam Simulator")
        self.root.geometry("1220x820")
        self.root.minsize(1024, 720)

        self.question_bank = self.load_question_bank()
        self.questions_by_core_domain = self.group_by_core_and_domain(self.question_bank)
        self.progress_store = ProgressStore(TRACKS, MODE_TEMPLATES, SESSION_HISTORY_LIMIT)
        self.reporting_engine = ReportingEngine(
            self.progress_store,
            TRACKS,
            PRACTICE_PASSING_PERCENT,
            SESSION_TREND_WINDOW,
            TREND_FLAT_MARGIN,
        )
        self.progress_ui = ProgressUI(TRACKS, SESSION_TREND_WINDOW)
        self.results_ui = ResultsUI(PRACTICE_PASSING_PERCENT, SESSION_TREND_WINDOW)
        self.exam_ui = ExamUI(PRACTICE_PASSING_PERCENT, PBQ_PLACEHOLDER)
        self.selection_engine = SelectionEngine(
            self.progress_store,
            DIFFICULTY_BASE_WEIGHTS,
            WEAKNESS_BLUEPRINT_BIAS,
            DEFAULT_WEAKNESS_QUESTION_BIAS,
            MAX_DOMAIN_WEIGHT_BOOST,
            MODE_WEAKNESS_BLUEPRINT_BIAS,
            MODE_DIFFICULTY_WEIGHTS,
            MODE_STYLE_WEIGHTS,
            MODE_WEAKNESS_QUESTION_BIAS,
            MODE_MASTERY_BLEND,
            MASTERY_DIFFICULTY_WEIGHTS,
            MOCK_RECENT_HISTORY_WINDOW,
            MOCK_RECENT_QUESTION_PENALTY,
        )
        self.terminal_engine = TerminalSimEngine()
        self.bind_terminal_engine_methods()
        self.user_progress = self.load_user_progress()

        self.container = ttk.Frame(self.root, padding=18)
        self.container.pack(fill="both", expand=True)

        self.current_track = None
        self.current_mode = None
        self.session_questions = []
        self.session_blueprint = {}
        self.selection_history = []
        self.mousewheel_target = None
        self.current_question = 0
        self.responses = []
        self.flagged_questions = set()
        self.session_submitted = False
        self.timer_job = None
        self.time_remaining = 0
        self.last_session_record = None
        self.last_results_score = None
        self.results_review_text = None
        self.results_review_positions = {}
        self.results_question_positions = {}
        self.results_session_objective_ids = set()
        self.review_jump_objective_id = None
        self.review_jump_match_index = 0
        self.review_jump_summary_label = None
        self.review_jump_prev_button = None
        self.review_jump_next_button = None
        self.jump_unanswered_button = None
        self.jump_incomplete_button = None
        self.jump_flagged_button = None
        self.single_answer_var = None
        self.multi_answer_vars = []
        self.pbq_answer_vars = []
        self.terminal_command_var = None
        self.terminal_final_var = None
        self.terminal_output = None
        self.terminal_prompt_label = None
        self.terminal_status_label = None
        self.answer_widgets = []

        self.build_styles()
        self.root.bind_all("<MouseWheel>", self.handle_global_mousewheel, add="+")
        self.root.bind_all("<Button-4>", self.handle_global_mousewheel_up, add="+")
        self.root.bind_all("<Button-5>", self.handle_global_mousewheel_down, add="+")
        self.show_start_screen()

    @classmethod
    def create_headless(cls):
        app = cls.__new__(cls)
        app.root = None
        app.question_bank = app.load_question_bank()
        app.questions_by_core_domain = app.group_by_core_and_domain(app.question_bank)
        app.progress_store = ProgressStore(TRACKS, MODE_TEMPLATES, SESSION_HISTORY_LIMIT)
        app.reporting_engine = ReportingEngine(
            app.progress_store,
            TRACKS,
            PRACTICE_PASSING_PERCENT,
            SESSION_TREND_WINDOW,
            TREND_FLAT_MARGIN,
        )
        app.progress_ui = ProgressUI(TRACKS, SESSION_TREND_WINDOW)
        app.results_ui = ResultsUI(PRACTICE_PASSING_PERCENT, SESSION_TREND_WINDOW)
        app.exam_ui = ExamUI(PRACTICE_PASSING_PERCENT, PBQ_PLACEHOLDER)
        app.selection_engine = SelectionEngine(
            app.progress_store,
            DIFFICULTY_BASE_WEIGHTS,
            WEAKNESS_BLUEPRINT_BIAS,
            DEFAULT_WEAKNESS_QUESTION_BIAS,
            MAX_DOMAIN_WEIGHT_BOOST,
            MODE_WEAKNESS_BLUEPRINT_BIAS,
            MODE_DIFFICULTY_WEIGHTS,
            MODE_STYLE_WEIGHTS,
            MODE_WEAKNESS_QUESTION_BIAS,
            MODE_MASTERY_BLEND,
            MASTERY_DIFFICULTY_WEIGHTS,
            MOCK_RECENT_HISTORY_WINDOW,
            MOCK_RECENT_QUESTION_PENALTY,
        )
        app.terminal_engine = TerminalSimEngine()
        app.bind_terminal_engine_methods()
        app.user_progress = app.load_user_progress()
        app.current_track = None
        app.current_mode = None
        app.session_questions = []
        app.session_blueprint = {}
        app.selection_history = []
        app.last_session_record = None
        app.last_results_score = None
        app.results_review_text = None
        app.results_review_positions = {}
        app.results_question_positions = {}
        app.results_session_objective_ids = set()
        app.review_jump_objective_id = None
        app.review_jump_match_index = 0
        app.review_jump_summary_label = None
        app.review_jump_prev_button = None
        app.review_jump_next_button = None
        app.jump_unanswered_button = None
        app.jump_incomplete_button = None
        app.jump_flagged_button = None
        return app

    @staticmethod
    def load_question_bank():
        question_bank = questions.questions
        assert_valid_question_bank(question_bank)
        return question_bank

    def build_styles(self):
        style = ttk.Style()
        if "vista" in style.theme_names():
            style.theme_use("vista")

        style.configure("Title.TLabel", font=("Segoe UI", 24, "bold"))
        style.configure("Section.TLabel", font=("Segoe UI", 13, "bold"))
        style.configure("Question.TLabel", font=("Segoe UI", 16, "bold"))
        style.configure("Meta.TLabel", font=("Segoe UI", 10, "bold"))
        style.configure("Body.TLabel", font=("Segoe UI", 11))
        style.configure("Link.TLabel", font=("Segoe UI", 11, "underline"), foreground="#1d4ed8")
        style.configure("Primary.TButton", font=("Segoe UI", 11, "bold"))

    def default_user_progress(self):
        return self.progress_store.default_user_progress()

    def safe_progress_int(self, value):
        return self.progress_store.safe_progress_int(value)

    def safe_progress_float(self, value):
        return self.progress_store.safe_progress_float(value)

    def normalize_percentage(self, value):
        return self.progress_store.normalize_percentage(value)

    def normalize_user_progress_entry(self, entry):
        return self.progress_store.normalize_user_progress_entry(entry)

    def normalize_session_history_objective_entry(self, objective, entry):
        return self.progress_store.normalize_session_history_objective_entry(objective, entry)

    def normalize_session_history_entry(self, entry):
        return self.progress_store.normalize_session_history_entry(entry)

    def normalize_user_progress(self, data):
        return self.progress_store.normalize_user_progress(data)

    def current_progress_timestamp(self):
        return self.progress_store.current_progress_timestamp()

    def question_is_interactive(self, question):
        return question.get("question_type", "multiple_choice") != "multiple_choice"

    def question_is_pbq_like(self, question):
        return question.get("question_type", "multiple_choice") in PBQ_LIKE_TYPES

    def build_completed_session_record(self, score=None, timestamp=None):
        timestamp = timestamp or self.current_progress_timestamp()
        points_available = float(len(self.session_questions))
        score = score if score is not None else sum(response.get("points", 0.0) for response in self.responses)
        score_percentage = round((score / points_available) * 100) if points_available else 0

        interactive_points = 0.0
        interactive_count = 0
        pbq_like_points = 0.0
        pbq_like_count = 0
        objective_results = {}

        for index, question in enumerate(self.session_questions):
            points = self.safe_progress_float(self.responses[index].get("points", 0.0))
            objective = question.get("objective") or "Unmapped Objective"
            entry = objective_results.setdefault(
                objective,
                {
                    "objective_id": question.get("objective_id", objective),
                    "objective_title": question.get("objective_title", objective),
                    "points": 0.0,
                    "total": 0,
                    "interactive": 0,
                    "pbq_like": 0,
                },
            )
            entry["points"] += points
            entry["total"] += 1

            if self.question_is_interactive(question):
                interactive_points += points
                interactive_count += 1
                entry["interactive"] += 1
            if self.question_is_pbq_like(question):
                pbq_like_points += points
                pbq_like_count += 1
                entry["pbq_like"] += 1

        for entry in objective_results.values():
            entry["points"] = round(entry["points"], 2)
            entry["percentage"] = round((entry["points"] / entry["total"]) * 100) if entry["total"] else 0

        weighted_objective_total = sum(entry["total"] for entry in objective_results.values())
        weighted_objective_points = sum(entry["points"] for entry in objective_results.values())
        objective_mastery_percentage = round(
            (weighted_objective_points / weighted_objective_total) * 100
        ) if weighted_objective_total else score_percentage

        record = {
            "timestamp": timestamp,
            "core": self.current_track.get("core") if self.current_track else None,
            "series_code": self.current_track.get("series_code") if self.current_track else None,
            "mode_key": self.current_mode.get("key") if self.current_mode else None,
            "mode_label": self.current_mode.get("label") if self.current_mode else None,
            "question_count": len(self.session_questions),
            "score_percentage": score_percentage,
            "objective_mastery_percentage": objective_mastery_percentage,
            "interactive_count": interactive_count,
            "interactive_percentage": round((interactive_points / interactive_count) * 100) if interactive_count else 0,
            "pbq_like_count": pbq_like_count,
            "pbq_like_percentage": round((pbq_like_points / pbq_like_count) * 100) if pbq_like_count else 0,
            "objective_results": objective_results,
        }
        return self.normalize_session_history_entry(record)

    def save_user_progress(self, progress=None):
        progress_to_save = self.user_progress if progress is None else progress
        saved_progress = self.progress_store.save_user_progress(progress_to_save)
        self.user_progress = saved_progress
        return saved_progress

    def load_legacy_user_progress(self):
        return self.progress_store.load_legacy_user_progress()

    def load_user_progress(self):
        progress = self.progress_store.load_user_progress()
        self.user_progress = progress
        return progress

    def update_user_progress_from_session(self):
        timestamp = self.current_progress_timestamp()
        progress = self.normalize_user_progress(self.user_progress)
        objectives = progress.setdefault("objectives", {})
        session_record = self.build_completed_session_record(timestamp=timestamp)

        for index, question in enumerate(self.session_questions):
            objective = question.get("objective") or "Unmapped Objective"
            entry = objectives.setdefault(objective, self.normalize_user_progress_entry({}))
            entry["attempted"] += 1
            if self.responses[index]["points"] >= 0.999:
                entry["correct"] += 1
            else:
                entry["incorrect"] += 1
            entry["last_updated"] = timestamp

        progress["sessions_completed"] += 1
        progress["last_updated"] = timestamp
        progress["session_history"] = (progress.get("session_history", []) + [session_record])[-SESSION_HISTORY_LIMIT:]
        self.last_session_record = session_record
        self.save_user_progress(progress)

    def get_objective_weakness_scores(self, track):
        return self.selection_engine.get_objective_weakness_scores(self.question_bank, self.user_progress, track)

    def get_objective_accuracy_scores(self, track):
        return self.selection_engine.get_objective_accuracy_scores(self.question_bank, self.user_progress, track)

    def get_domain_weakness_scores(self, track):
        return self.selection_engine.get_domain_weakness_scores(self.question_bank, self.user_progress, track)

    def blueprint_weakness_bias(self):
        return self.selection_engine.blueprint_mode_bias(self.current_mode)

    def get_adjusted_domain_weights(self, track, bias_strength=None, max_boost=MAX_DOMAIN_WEIGHT_BOOST):
        return self.selection_engine.get_adjusted_domain_weights(
            self.question_bank,
            self.user_progress,
            track,
            self.current_mode,
            bias_strength,
            max_boost,
        )

    def normalize_question_difficulty(self, value):
        return self.selection_engine.normalize_question_difficulty(value)

    def normalize_question_style(self, value):
        return self.selection_engine.normalize_question_style(value)

    def objective_mastery_band(self, objective_accuracy):
        return self.selection_engine.objective_mastery_band(objective_accuracy)

    def question_difficulty_weight(self, question, objective_accuracy_scores):
        return self.selection_engine.question_difficulty_weight(
            question,
            objective_accuracy_scores,
            self.current_mode,
        )

    def question_style_weight(self, question):
        return self.selection_engine.question_style_weight(question, self.current_mode)

    def weakness_question_bias(self):
        return self.selection_engine.weakness_question_bias(self.current_mode)

    def recent_history_for_mode(self, window=None):
        return self.selection_engine.recent_history_for_mode(
            self.selection_history,
            self.current_track,
            self.current_mode,
            window,
        )

    def recent_question_penalty(self, question):
        return self.selection_engine.recent_question_penalty(
            question,
            self.selection_history,
            self.current_track,
            self.current_mode,
        )

    def weighted_question_order(self, questions_for_domain, objective_scores, objective_accuracy_scores):
        return self.selection_engine.weighted_question_order(
            questions_for_domain,
            objective_scores,
            objective_accuracy_scores,
            self.current_track,
            self.current_mode,
            self.selection_history,
        )

    def clear_container(self):
        if self.timer_job is not None:
            self.root.after_cancel(self.timer_job)
            self.timer_job = None
        for child in self.container.winfo_children():
            child.destroy()

    def group_by_core_and_domain(self, question_bank):
        grouped = {}
        for item in question_bank:
            grouped.setdefault(item["core"], {}).setdefault(item["domain"], []).append(item)
        return grouped

    def bank_count_for_core(self, core):
        return sum(len(items) for items in self.questions_by_core_domain.get(core, {}).values())

    def advanced_item_count_for_core(self, core):
        return sum(
            1
            for items in self.questions_by_core_domain.get(core, {}).values()
            for item in items
            if item.get("question_type") != "multiple_choice"
        )

    def show_start_screen(self):
        self.clear_container()

        header = ttk.Frame(self.container)
        header.pack(fill="x", pady=(0, 18))

        header_top = ttk.Frame(header)
        header_top.pack(fill="x")
        title_frame = ttk.Frame(header_top)
        title_frame.pack(side="left", fill="x", expand=True)
        ttk.Label(title_frame, text="CompTIA A+ Exam Simulator", style="Title.TLabel").pack(anchor="w")
        actions_frame = ttk.Frame(header_top)
        actions_frame.pack(side="right")
        ttk.Button(actions_frame, text="View Progress", command=self.open_progress_from_home).pack(side="right")
        ttk.Label(
            header,
            text=CURRENT_SERIES_NOTE,
            style="Body.TLabel",
            wraplength=1080,
            justify="left",
        ).pack(anchor="w", pady=(8, 0))

        ttk.Label(
            header,
            text=(
                "This simulator now runs separate Core 1 and Core 2 tracks, weights domains by the current "
                "V15 blueprint, and keeps review behavior closer to a real exam."
            ),
            style="Body.TLabel",
            wraplength=1080,
            justify="left",
        ).pack(anchor="w", pady=(8, 0))

        tracks_frame = ttk.Frame(self.container)
        tracks_frame.pack(fill="both", expand=True)
        tracks_frame.columnconfigure(0, weight=1)
        tracks_frame.columnconfigure(1, weight=1)

        for column, core in enumerate(("Core 1", "Core 2")):
            track = TRACKS[core]
            card = ttk.LabelFrame(tracks_frame, text=f"{track['label']} | {track['series_code']}", padding=16)
            card.grid(row=0, column=column, sticky="nsew", padx=(0, 10) if column == 0 else (10, 0))
            card.columnconfigure(0, weight=1)

            available_count = self.bank_count_for_core(core)
            advanced_count = self.advanced_item_count_for_core(core)

            ttk.Label(card, text=track["description"], style="Body.TLabel", wraplength=500, justify="left").pack(anchor="w")
            ttk.Label(
                card,
                text=(
                    f"Local bank: {available_count} questions | Advanced items: {advanced_count} | "
                    f"Official exam: up to {track['official_max_questions']} questions in {track['official_time_limit']} minutes"
                ),
                style="Meta.TLabel",
                wraplength=500,
                justify="left",
            ).pack(anchor="w", pady=(8, 12))

            weights_frame = ttk.LabelFrame(card, text="Domain Weighting", padding=12)
            weights_frame.pack(fill="x")
            for domain, weight in track["weights"].items():
                local_count = len(self.questions_by_core_domain.get(core, {}).get(domain, []))
                ttk.Label(
                    weights_frame,
                    text=f"{domain}: target {weight}% | local bank {local_count}",
                    style="Body.TLabel",
                ).pack(anchor="w", pady=2)

            mode_frame = ttk.LabelFrame(card, text="Practice Modes", padding=12)
            mode_frame.pack(fill="x", pady=(14, 0))
            for mode in MODE_TEMPLATES:
                session_count = min(mode["count"], available_count)
                row = ttk.Frame(mode_frame)
                row.pack(fill="x", pady=6)
                ttk.Label(
                    row,
                    text=f"{mode['label']} | {session_count} questions | {mode['minutes']} minutes",
                    style="Section.TLabel",
                ).pack(anchor="w")
                ttk.Label(
                    row,
                    text=mode["description"],
                    style="Body.TLabel",
                    wraplength=480,
                    justify="left",
                ).pack(anchor="w", pady=(3, 5))
                ttk.Button(
                    row,
                    text=f"Start {mode['label']}",
                    style="Primary.TButton",
                    command=lambda track=track, mode=mode: self.start_exam(track, mode),
                ).pack(anchor="w")

    def open_progress_from_home(self):
        self.show_progress_screen(self.show_start_screen, "Back to Home")

    def open_progress_from_results(self):
        self.show_progress_screen(self.return_to_results_screen, "Back to Results")

    def open_progress_from_exam(self):
        self.show_progress_screen(self.return_to_exam_screen, "Back to Exam")

    def return_to_exam_screen(self):
        if not self.session_questions or self.current_track is None or self.current_mode is None:
            self.show_start_screen()
            return
        self.show_exam_screen()
        self.load_question()
        if not self.session_submitted:
            self.tick_timer()

    def return_to_results_screen(self):
        if self.last_results_score is None or not self.session_questions:
            self.show_start_screen()
            return
        self.show_results(self.last_results_score)

    def show_progress_screen(self, return_action=None, return_label="Back to Home"):
        return self.progress_ui.show_progress_screen(self, return_action, return_label)

    def create_readonly_scrolled_text(self, parent, **text_kwargs):
        text_widget = tk.Text(
            parent,
            wrap="word",
            font=("Segoe UI", 10),
            cursor="arrow",
            **text_kwargs,
        )
        scrollbar = ttk.Scrollbar(parent, orient="vertical", command=text_widget.yview)
        text_widget.config(yscrollcommand=scrollbar.set)
        self.bind_readonly_scroll_target(text_widget, scrollbar, parent)
        return text_widget, scrollbar

    def bind_readonly_scroll_target(self, text_widget, scrollbar, parent):
        for widget in (text_widget, scrollbar, parent):
            widget.bind("<Enter>", lambda _event, target=text_widget: self.set_mousewheel_target(target), add="+")
            widget.bind("<Leave>", self.clear_mousewheel_target, add="+")

    def set_mousewheel_target(self, text_widget):
        self.mousewheel_target = text_widget

    def clear_mousewheel_target(self, _event=None):
        if self.root is None:
            self.mousewheel_target = None
            return
        hovered = self.root.winfo_containing(self.root.winfo_pointerx(), self.root.winfo_pointery())
        if hovered is self.mousewheel_target:
            return
        self.mousewheel_target = None

    def handle_global_mousewheel(self, event):
        if self.mousewheel_target is None:
            return None
        return self.scroll_text_with_mousewheel(self.mousewheel_target, event)

    def handle_global_mousewheel_up(self, _event):
        if self.mousewheel_target is None:
            return None
        return self.scroll_text_by_units(self.mousewheel_target, -1)

    def handle_global_mousewheel_down(self, _event):
        if self.mousewheel_target is None:
            return None
        return self.scroll_text_by_units(self.mousewheel_target, 1)

    def scroll_text_with_mousewheel(self, text_widget, event):
        delta = event.delta
        if delta == 0:
            return "break"
        step = max(1, abs(delta) // 120)
        units = -step if delta > 0 else step
        text_widget.yview_scroll(units, "units")
        return "break"

    def scroll_text_by_units(self, text_widget, units):
        text_widget.yview_scroll(units, "units")
        return "break"

    def finalize_readonly_text(self, text_widget):
        text_widget.update_idletasks()
        text_widget.mark_set("insert", "1.0")
        text_widget.yview_moveto(0)
        text_widget.config(state="disabled")

    def make_results_link_label(self, parent, text, objective_id, wraplength=360):
        if objective_id in self.results_session_objective_ids:
            label = ttk.Label(
                parent,
                text=text,
                style="Link.TLabel",
                wraplength=wraplength,
                justify="left",
                cursor="hand2",
            )
            label.bind("<Button-1>", lambda _event, target=objective_id: self.jump_to_review_objective(target))
        else:
            label = ttk.Label(
                parent,
                text=text,
                style="Body.TLabel",
                wraplength=wraplength,
                justify="left",
            )
        label.pack(anchor="w", pady=1)
        return label

    def register_review_match(self, objective_id, start_index, end_index, question_number):
        if not objective_id:
            return
        self.results_review_positions.setdefault(objective_id, []).append(
            {
                "start": start_index,
                "end": end_index,
                "question_number": question_number,
            }
        )

    def register_review_question(self, question_number, start_index, end_index):
        self.results_question_positions[question_number] = {
            "start": start_index,
            "end": end_index,
        }

    def highlight_review_range(self, start_index, end_index):
        if self.results_review_text is None:
            return
        was_disabled = str(self.results_review_text.cget("state")) == "disabled"
        if was_disabled:
            self.results_review_text.config(state="normal")
        self.results_review_text.tag_remove("review_active_match", "1.0", "end")
        self.results_review_text.tag_add("review_active_match", start_index, end_index)
        if was_disabled:
            self.results_review_text.config(state="disabled")
        self.results_review_text.see(start_index)
        self.results_review_text.mark_set("insert", start_index)

    def jump_to_review_question(self, question_number, summary_text=None):
        match = self.results_question_positions.get(question_number)
        if not match:
            return
        self.review_jump_objective_id = None
        self.review_jump_match_index = 0
        self.highlight_review_range(match["start"], match["end"])
        if self.review_jump_summary_label is not None:
            self.review_jump_summary_label.config(
                text=summary_text or f"Question {question_number} | Detailed review entry"
            )
        if self.review_jump_prev_button is not None:
            self.review_jump_prev_button.config(state="disabled")
        if self.review_jump_next_button is not None:
            self.review_jump_next_button.config(state="disabled")

    def jump_to_review_objective(self, objective_id):
        matches = self.results_review_positions.get(objective_id, [])
        if not matches or self.results_review_text is None:
            return
        self.review_jump_objective_id = objective_id
        self.review_jump_match_index = 0
        self.show_review_match()

    def step_review_match(self, direction):
        if not self.review_jump_objective_id:
            return
        matches = self.results_review_positions.get(self.review_jump_objective_id, [])
        if not matches:
            return
        self.review_jump_match_index = (self.review_jump_match_index + direction) % len(matches)
        self.show_review_match()

    def show_review_match(self):
        if self.results_review_text is None or not self.review_jump_objective_id:
            return
        matches = self.results_review_positions.get(self.review_jump_objective_id, [])
        if not matches:
            return

        match = matches[self.review_jump_match_index]
        self.highlight_review_range(match["start"], match["end"])

        if self.review_jump_summary_label is not None:
            self.review_jump_summary_label.config(
                text=(
                    f"{self.review_jump_objective_id} | "
                    f"match {self.review_jump_match_index + 1} of {len(matches)} | "
                    f"question {match['question_number']}"
                )
            )
        if self.review_jump_prev_button is not None:
            self.review_jump_prev_button.config(state="normal" if len(matches) > 1 else "disabled")
        if self.review_jump_next_button is not None:
            self.review_jump_next_button.config(state="normal" if len(matches) > 1 else "disabled")

    def resolve_session_mode(self, track, mode):
        return self.selection_engine.resolve_session_mode(self.questions_by_core_domain, track, mode)

    def prepare_session_selection(self, track, mode):
        available_count, resolved_mode, blueprint, session_questions, selection_history = (
            self.selection_engine.prepare_session_selection(
                track,
                mode,
                self.question_bank,
                self.questions_by_core_domain,
                self.user_progress,
                self.selection_history,
            )
        )
        self.selection_history = selection_history
        return available_count, resolved_mode, blueprint, session_questions

    def start_exam(self, track, mode):
        available_count, resolved_mode, session_blueprint, session_questions = self.prepare_session_selection(track, mode)
        if resolved_mode["count"] == 0:
            messagebox.showerror("No Questions", f"No questions are available for {track['label']}.")
            return

        self.current_track = track
        self.current_mode = resolved_mode
        self.session_blueprint = session_blueprint
        self.session_questions = session_questions
        self.current_question = 0
        self.responses = [{"selected": None, "correct": False, "points": 0.0} for _ in self.session_questions]
        self.flagged_questions = set()
        self.session_submitted = False
        self.last_session_record = None
        self.time_remaining = mode["minutes"] * 60

        self.show_exam_screen()
        self.load_question()
        self.tick_timer()

    def build_domain_blueprint(self, track, count):
        return self.selection_engine.build_domain_blueprint(
            track,
            count,
            self.question_bank,
            self.questions_by_core_domain,
            self.user_progress,
            self.current_mode,
        )

    def build_session_questions(self, core, blueprint):
        return self.selection_engine.build_session_questions(
            core,
            blueprint,
            self.question_bank,
            self.questions_by_core_domain,
            self.user_progress,
            self.current_track,
            self.current_mode,
            self.selection_history,
        )

    def show_exam_screen(self):
        return self.exam_ui.show_exam_screen(self)

    def load_question(self):
        return self.exam_ui.load_question(self)

    def question_type_label(self, question):
        return self.exam_ui.question_type_label(self, question)

    def terminal_has_final_choice(self, question):
        return self.terminal_engine.terminal_has_final_choice(question)

    def question_instructions(self, question):
        return self.exam_ui.question_instructions(self, question)

    def render_question_inputs(self, question, selected):
        return self.exam_ui.render_question_inputs(self, question, selected)

    def on_pbq_selection(self, _event):
        self.record_current_answer()

    def bind_terminal_engine_methods(self):
        for name in (
            "normalize_terminal_command",
            "build_terminal_initial_state",
            "prompt_directory",
            "canonicalize_terminal_path",
            "display_terminal_path",
            "get_terminal_cwd",
            "terminal_prompt_for_state",
            "expand_terminal_variables",
            "split_terminal_arguments",
            "split_terminal_unquoted",
            "parse_terminal_output_redirection",
            "parse_terminal_input_redirection",
            "normalize_terminal_path",
            "filesystem_key",
            "terminal_has_wildcards",
            "parent_terminal_path",
            "prepare_terminal_filesystem",
            "ensure_terminal_directory",
            "filesystem_enabled",
            "get_terminal_filesystem_entry",
            "set_terminal_filesystem_entry",
            "remove_terminal_filesystem_entry",
            "rename_terminal_filesystem_entry",
            "list_terminal_directory_entries",
            "expand_terminal_glob",
            "format_terminal_dir_output",
            "write_terminal_file",
            "decode_terminal_text_argument",
            "format_terminal_editor_view",
            "open_terminal_editor",
            "get_terminal_editor",
            "close_terminal_editor",
            "terminal_editor_content",
            "write_terminal_editor_buffer",
            "terminal_editor_help_text",
            "terminal_editor_intro_text",
            "handle_terminal_editor_input",
            "terminal_condition_matches",
            "get_terminal_state_value",
            "set_terminal_state_value",
            "terminal_rule_matches",
            "terminal_conditions_met",
            "apply_terminal_effects",
            "terminal_builtin_response",
            "terminal_segment_response",
            "terminal_command_response",
            "terminal_output_for_command",
            "expand_terminal_command_history",
            "simulate_terminal_session",
            "terminal_state_progress",
            "terminal_requirement_matches",
            "describe_terminal_requirement",
            "terminal_task_status_text",
        ):
            setattr(self, name, getattr(self.terminal_engine, name))

    def render_terminal_history(self, question, selected):
        return self.exam_ui.render_terminal_history(self, question, selected)

    def run_terminal_command(self, _event=None):
        question = self.session_questions[self.current_question]
        if question.get("question_type") != "terminal_sim" or self.terminal_command_var is None:
            return

        raw_command = self.terminal_command_var.get().strip()
        if not raw_command:
            return

        existing = self.responses[self.current_question]["selected"]
        existing_commands = list(existing.get("commands", [])) if isinstance(existing, dict) else []
        final_choice = existing.get("final_choice") if isinstance(existing, dict) else None
        existing_commands.append(raw_command)

        self.responses[self.current_question]["selected"] = {
            "commands": existing_commands,
            "final_choice": final_choice,
        }
        self.terminal_command_var.set("")
        self.render_terminal_history(question, self.responses[self.current_question]["selected"])
        self.record_current_answer()

    def collect_current_selection(self, question):
        question_type = question.get("question_type", "multiple_choice")

        if question_type in ("multiple_choice", "pbq_style"):
            if self.single_answer_var is None:
                return None
            value = self.single_answer_var.get()
            return None if value == -1 else value

        if question_type == "multiple_response":
            selected = [index for index, variable in enumerate(self.multi_answer_vars) if variable.get()]
            return selected or None

        if question_type == "pbq_match":
            values = [variable.get() for variable in self.pbq_answer_vars]
            return values if any(value != PBQ_PLACEHOLDER for value in values) else None

        if question_type == "terminal_sim":
            existing = self.responses[self.current_question]["selected"]
            commands = list(existing.get("commands", [])) if isinstance(existing, dict) else []
            if self.terminal_final_var is None:
                final_choice = None
            else:
                value = self.terminal_final_var.get()
                final_choice = None if value == -1 else value
            if not commands and final_choice is None:
                return None
            return {"commands": commands, "final_choice": final_choice}

        return None

    def is_response_complete(self, question, selected):
        question_type = question.get("question_type", "multiple_choice")

        if selected is None:
            return False
        if question_type in ("multiple_choice", "pbq_style"):
            return isinstance(selected, int) and selected >= 0
        if question_type == "multiple_response":
            required = question.get("selection_count")
            return len(selected) > 0 and (required is None or len(selected) == required)
        if question_type == "pbq_match":
            return len(selected) == len(question["prompts"]) and all(value != PBQ_PLACEHOLDER for value in selected)
        if question_type == "terminal_sim":
            return self.terminal_engine.terminal_is_response_complete(question, selected)
        return False

    def status_text(self, index):
        question = self.session_questions[index]
        response = self.responses[index]
        if response["selected"] is None:
            status = "Unanswered"
        elif self.is_response_complete(question, response["selected"]):
            status = "Answered"
        else:
            status = "In progress"
        parts = [status]
        if index in self.flagged_questions:
            parts.append("Flagged")
        return " | ".join(parts)

    def record_current_answer(self):
        question = self.session_questions[self.current_question]
        self.responses[self.current_question]["selected"] = self.collect_current_selection(question)
        if question.get("question_type") == "terminal_sim" and self.terminal_status_label is not None:
            self.terminal_status_label.config(
                text=self.terminal_task_status_text(question, self.responses[self.current_question]["selected"])
            )
        self.status_label.config(text=self.status_text(self.current_question))
        self.refresh_navigator()
        answered_count = sum(
            1
            for index in range(len(self.responses))
            if self.is_response_complete(self.session_questions[index], self.responses[index]["selected"])
        )
        self.progress_label.config(
            text=f"Answered {answered_count}/{len(self.session_questions)} | Current {self.current_question + 1}"
        )

    def clear_current_answer(self):
        self.responses[self.current_question]["selected"] = None
        self.load_question()

    def first_unanswered_index(self):
        for index, response in enumerate(self.responses):
            if response["selected"] is None:
                return index
        return None

    def first_incomplete_index(self):
        for index, question in enumerate(self.session_questions):
            selected = self.responses[index]["selected"]
            if selected is not None and not self.is_response_complete(question, selected):
                return index
        return None

    def first_flagged_index(self):
        return min(self.flagged_questions) if self.flagged_questions else None

    def go_to_first_unanswered(self):
        index = self.first_unanswered_index()
        if index is not None:
            self.go_to_question(index)

    def go_to_first_incomplete(self):
        index = self.first_incomplete_index()
        if index is not None:
            self.go_to_question(index)

    def go_to_first_flagged(self):
        index = self.first_flagged_index()
        if index is not None:
            self.go_to_question(index)

    def jump_from_review_window(self, review_window, callback):
        review_window.destroy()
        callback()

    def session_is_active(self):
        return bool(self.session_questions) and self.current_track is not None and self.current_mode is not None

    def abandon_current_session(self):
        self.current_track = None
        self.current_mode = None
        self.session_questions = []
        self.session_blueprint = {}
        self.current_question = 0
        self.responses = []
        self.flagged_questions = set()
        self.session_submitted = False
        self.time_remaining = 0
        self.jump_unanswered_button = None
        self.jump_incomplete_button = None
        self.jump_flagged_button = None

    def confirm_return_home_from_exam(self):
        if not self.session_is_active():
            self.show_start_screen()
            return
        if self.root is None:
            self.abandon_current_session()
            return

        complete_answers = sum(
            1
            for index, response in enumerate(self.responses)
            if self.is_response_complete(self.session_questions[index], response["selected"])
        )
        confirmation = messagebox.askyesno(
            "Leave Current Session?",
            (
                "Return to the main menu and abandon this in-progress session?\n\n"
                f"Completed answers: {complete_answers}/{len(self.session_questions)}\n"
                f"Flagged questions: {len(self.flagged_questions)}\n\n"
                "Progress from this session is only saved after submission."
            ),
            parent=self.root,
        )
        if not confirmation:
            return

        self.abandon_current_session()
        self.show_start_screen()

    def go_to_question(self, index):
        self.current_question = index
        self.load_question()

    def previous_question(self):
        if self.current_question > 0:
            self.current_question -= 1
            self.load_question()

    def next_question(self):
        if self.current_question < len(self.session_questions) - 1:
            self.current_question += 1
            self.load_question()
        else:
            self.show_review_screen()

    def toggle_flag(self):
        if self.current_question in self.flagged_questions:
            self.flagged_questions.remove(self.current_question)
        else:
            self.flagged_questions.add(self.current_question)
        self.flag_button.config(
            text="Unflag Question" if self.current_question in self.flagged_questions else "Flag for Review"
        )
        self.status_label.config(text=self.status_text(self.current_question))
        self.refresh_navigator()

    def refresh_navigator(self):
        answered = 0
        in_progress = 0
        flagged = len(self.flagged_questions)
        for index, button in enumerate(self.navigator_buttons):
            question = self.session_questions[index]
            selected = self.responses[index]["selected"]
            complete = self.is_response_complete(question, selected)
            partial = selected is not None and not complete
            if complete:
                answered += 1
            elif partial:
                in_progress += 1

            background = "#f3f4f6"
            foreground = "#111827"
            if index == self.current_question:
                background = "#2563eb"
                foreground = "white"
            elif index in self.flagged_questions and complete:
                background = "#f59e0b"
            elif index in self.flagged_questions:
                background = "#fcd34d"
            elif complete:
                background = "#86efac"
            elif partial:
                background = "#bfdbfe"

            button.config(
                text=str(index + 1),
                bg=background,
                fg=foreground,
                activebackground=background,
                activeforeground=foreground,
            )

        unanswered = len(self.responses) - answered - in_progress
        first_unanswered = self.first_unanswered_index()
        first_incomplete = self.first_incomplete_index()
        first_flagged = self.first_flagged_index()
        self.nav_summary_label.config(
            text=(
                f"Answered: {answered}\n"
                f"In progress: {in_progress}\n"
                f"Unanswered: {unanswered}\n"
                f"Flagged: {flagged}\n\n"
                "Jump tools take you to the first question that still needs attention.\n\n"
                "Blue: current\nGreen: answered\nLight blue: partial\nYellow: flagged"
            )
        )
        if self.jump_unanswered_button is not None:
            self.jump_unanswered_button.config(
                text=f"First Unanswered ({unanswered})",
                state="normal" if first_unanswered is not None else "disabled",
            )
        if self.jump_incomplete_button is not None:
            self.jump_incomplete_button.config(
                text=f"First Incomplete ({in_progress})",
                state="normal" if first_incomplete is not None else "disabled",
            )
        if self.jump_flagged_button is not None:
            self.jump_flagged_button.config(
                text=f"First Flagged ({flagged})",
                state="normal" if first_flagged is not None else "disabled",
            )

    def tick_timer(self):
        self.time_label.config(text=f"Time Remaining: {self.format_time(self.time_remaining)}")
        if self.time_remaining <= 0:
            self.timer_job = None
            messagebox.showinfo("Time Expired", "The session time has ended. Your exam will be submitted.")
            self.submit_exam()
            return

        self.time_remaining -= 1
        self.timer_job = self.root.after(1000, self.tick_timer)

    def format_time(self, total_seconds):
        minutes = total_seconds // 60
        seconds = total_seconds % 60
        return f"{minutes:02d}:{seconds:02d}"

    def show_review_screen(self):
        return self.exam_ui.show_review_screen(self)

    def submit_from_review(self, review_window):
        review_window.destroy()
        self.submit_exam()

    def score_response(self, question, selected):
        question_type = question.get("question_type", "multiple_choice")
        if selected is None:
            return 0.0

        if question_type in ("multiple_choice", "pbq_style"):
            return 1.0 if selected == question["answer"] else 0.0

        if question_type == "multiple_response":
            return 1.0 if set(selected) == set(question["answer"]) else 0.0

        if question_type == "pbq_match":
            correct_answers = question["answer"]
            matched = sum(
                1
                for index, correct_answer in enumerate(correct_answers)
                if index < len(selected) and selected[index] == correct_answer
            )
            return matched / len(correct_answers)

        if question_type == "terminal_sim":
            return self.terminal_engine.score_terminal_response(question, selected)

        return 0.0

    def format_points(self, value):
        if abs(value - round(value)) < 0.001:
            return str(int(round(value)))
        return f"{value:.1f}"

    def objective_readiness_label(self, percentage):
        return self.reporting_engine.objective_readiness_label(percentage)

    def readiness_band(self, percentage):
        return self.reporting_engine.readiness_band(percentage)

    def average_percentages(self, values):
        return self.reporting_engine.average_percentages(values)

    def build_trend_summary(self, values, window=SESSION_TREND_WINDOW):
        return self.reporting_engine.build_trend_summary(values, window)

    def format_percentage_value(self, value):
        return self.reporting_engine.format_percentage_value(value)

    def format_trend_delta(self, delta):
        return self.reporting_engine.format_trend_delta(delta)

    def trend_confidence_label(self, samples):
        return self.reporting_engine.trend_confidence_label(samples)

    def readiness_metric_explanation(self, metric):
        return self.reporting_engine.readiness_metric_explanation(metric)

    def build_core_readiness_summary(self, core):
        progress = self.normalize_user_progress(self.user_progress)
        metadata_lookup = self.objective_metadata_lookup(core)
        return self.reporting_engine.build_core_readiness_summary(progress, metadata_lookup, core)

    def build_readiness_snapshot(self, core):
        progress = self.normalize_user_progress(self.user_progress)
        return self.reporting_engine.build_readiness_snapshot(progress, core)

    def build_objective_trend_rows(self, core):
        metadata_lookup = self.objective_metadata_lookup(core)
        progress = self.normalize_user_progress(self.user_progress)
        return self.reporting_engine.build_objective_trend_rows(progress, metadata_lookup, core)

    def build_objective_insight_rows(self, core):
        progress = self.normalize_user_progress(self.user_progress)
        metadata_lookup = self.objective_metadata_lookup(core)
        return self.reporting_engine.build_objective_insight_rows(progress, metadata_lookup, core)

    def objective_has_established_confidence(self, row):
        return self.reporting_engine.objective_has_established_confidence(row)

    def build_recommended_focus_rows(self, core, limit=5):
        progress = self.normalize_user_progress(self.user_progress)
        metadata_lookup = self.objective_metadata_lookup(core)
        return self.reporting_engine.build_recommended_focus_rows(progress, metadata_lookup, core, limit)

    def build_most_improved_rows(self, core, limit=5):
        progress = self.normalize_user_progress(self.user_progress)
        metadata_lookup = self.objective_metadata_lookup(core)
        return self.reporting_engine.build_most_improved_rows(progress, metadata_lookup, core, limit)

    def build_needs_more_reps_rows(self, core, limit=5):
        progress = self.normalize_user_progress(self.user_progress)
        metadata_lookup = self.objective_metadata_lookup(core)
        return self.reporting_engine.build_needs_more_reps_rows(progress, metadata_lookup, core, limit)

    def progress_history_for_core(self, core, limit=None):
        progress = self.normalize_user_progress(self.user_progress)
        return self.reporting_engine.progress_history_for_core(progress, core, limit)

    def format_progress_timestamp(self, timestamp):
        return self.reporting_engine.format_progress_timestamp(timestamp)

    def build_weakest_accuracy_rows(self, core, limit=5):
        progress = self.normalize_user_progress(self.user_progress)
        metadata_lookup = self.objective_metadata_lookup(core)
        return self.reporting_engine.build_weakest_accuracy_rows(progress, metadata_lookup, core, limit)

    def build_core_progress_overview(self, core):
        progress = self.normalize_user_progress(self.user_progress)
        metadata_lookup = self.objective_metadata_lookup(core)
        return self.reporting_engine.build_core_progress_overview(progress, metadata_lookup, core)

    def render_core_progress_overview_card(self, parent, core):
        return self.progress_ui.render_core_progress_overview_card(self, parent, core)

    def populate_progress_tab(self, text_widget, core):
        return self.progress_ui.populate_progress_tab(self, text_widget, core)

    def objective_metadata_lookup(self, core=None):
        lookup = {}
        for question in self.question_bank:
            if core is not None and question.get("core") != core:
                continue
            objective = question.get("objective")
            if not objective or objective in lookup:
                continue
            lookup[objective] = {
                "objective_id": question.get("objective_id", objective),
                "objective_title": question.get("objective_title", objective),
                "core": question.get("core"),
            }
        return lookup

    def build_session_objective_stats(self):
        stats = {}
        for index, question in enumerate(self.session_questions):
            objective = question.get("objective") or "Unmapped Objective"
            difficulty = self.normalize_question_difficulty(question.get("difficulty"))
            question_type = question.get("question_type", "multiple_choice")
            entry = stats.setdefault(
                objective,
                {
                    "objective_id": question.get("objective_id", objective),
                    "objective_title": question.get("objective_title", objective),
                    "points": 0.0,
                    "total": 0,
                    "interactive": 0,
                    "difficulties": {"easy": 0, "medium": 0, "hard": 0},
                },
            )
            entry["points"] += self.responses[index]["points"]
            entry["total"] += 1
            entry["difficulties"][difficulty] += 1
            if question_type != "multiple_choice":
                entry["interactive"] += 1

        rows = []
        for objective, entry in stats.items():
            percentage = round((entry["points"] / entry["total"]) * 100) if entry["total"] else 0
            rows.append(
                {
                    **entry,
                    "objective": objective,
                    "percentage": percentage,
                    "readiness": self.objective_readiness_label(percentage),
                }
            )
        rows.sort(key=lambda item: (item["percentage"], item["total"], item["objective_id"]))
        return rows

    def build_objective_progress_rows(self, core, minimum_attempts=1):
        progress = self.normalize_user_progress(self.user_progress)
        objectives = progress.get("objectives", {}) or {}
        metadata_lookup = self.objective_metadata_lookup(core)
        rows = []
        for objective, entry in objectives.items():
            metadata = metadata_lookup.get(objective)
            if metadata is None:
                continue
            attempted = self.safe_progress_int(entry.get("attempted", 0))
            correct = self.safe_progress_int(entry.get("correct", 0))
            incorrect = self.safe_progress_int(entry.get("incorrect", 0))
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

    def format_selected_answer(self, question, selected):
        question_type = question.get("question_type", "multiple_choice")
        if selected is None:
            return "No answer selected"
        if question_type in ("multiple_choice", "pbq_style"):
            return question["options"][selected]
        if question_type == "multiple_response":
            return ", ".join(question["options"][index] for index in selected) or "No answer selected"
        if question_type == "pbq_match":
            return "\n".join(
                f"{prompt} -> {selected[index] if index < len(selected) else PBQ_PLACEHOLDER}"
                for index, prompt in enumerate(question["prompts"])
            )
        if question_type == "terminal_sim":
            return self.terminal_engine.format_terminal_selected_answer(question, selected)
        return "No answer selected"

    def format_correct_answer(self, question):
        question_type = question.get("question_type", "multiple_choice")
        if question_type in ("multiple_choice", "pbq_style"):
            return question["options"][question["answer"]]
        if question_type == "multiple_response":
            return ", ".join(question["options"][index] for index in question["answer"])
        if question_type == "pbq_match":
            return "\n".join(
                f"{prompt} -> {answer}"
                for prompt, answer in zip(question["prompts"], question["answer"])
            )
        if question_type == "terminal_sim":
            return self.terminal_engine.format_terminal_correct_answer(question)
        return ""

    def submit_exam(self):
        if self.session_submitted:
            return

        self.session_submitted = True
        if self.timer_job is not None:
            self.root.after_cancel(self.timer_job)
            self.timer_job = None

        score = 0.0
        for index, question in enumerate(self.session_questions):
            selected = self.responses[index]["selected"]
            points = self.score_response(question, selected)
            self.responses[index]["points"] = points
            self.responses[index]["correct"] = points >= 0.999
            score += points

        self.update_user_progress_from_session()
        self.show_results(score)

    def show_results(self, score):
        return self.results_ui.show_results(self, score)
