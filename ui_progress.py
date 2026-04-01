from tkinter import ttk


class ProgressUI:
    def __init__(self, tracks, session_trend_window):
        self.tracks = tracks
        self.session_trend_window = session_trend_window

    def show_progress_screen(self, app, return_action=None, return_label="Back to Home"):
        app.clear_container()

        header = ttk.Frame(app.container)
        header.pack(fill="x", pady=(0, 18))

        header_top = ttk.Frame(header)
        header_top.pack(fill="x")
        title_frame = ttk.Frame(header_top)
        title_frame.pack(side="left", fill="x", expand=True)
        ttk.Label(title_frame, text="Progress and Trends", style="Title.TLabel").pack(anchor="w")
        actions_frame = ttk.Frame(header_top)
        actions_frame.pack(side="right")
        ttk.Button(actions_frame, text="Main Menu", style="Primary.TButton", command=app.show_start_screen).pack(
            side="right"
        )
        if return_action is not None and return_action is not app.show_start_screen:
            ttk.Button(actions_frame, text=return_label, command=return_action).pack(side="right", padx=(0, 10))
        ttk.Label(
            header,
            text=(
                "This view summarizes readiness, recent session history, weak objectives, improvements, "
                "and low-confidence areas for each core."
            ),
            style="Body.TLabel",
            wraplength=1080,
            justify="left",
        ).pack(anchor="w", pady=(8, 0))

        overview_frame = ttk.Frame(app.container)
        overview_frame.pack(fill="x", pady=(0, 12))
        overview_frame.columnconfigure(0, weight=1)
        overview_frame.columnconfigure(1, weight=1)

        for column, core in enumerate(("Core 1", "Core 2")):
            card = self.render_core_progress_overview_card(app, overview_frame, core)
            card.grid(row=0, column=column, sticky="nsew", padx=(0, 10) if column == 0 else (10, 0))

        notebook = ttk.Notebook(app.container)
        notebook.pack(fill="both", expand=True)

        for core in ("Core 1", "Core 2"):
            tab = ttk.Frame(notebook, padding=12)
            notebook.add(tab, text=self.tracks[core]["label"])

            text_widget, scrollbar = app.create_readonly_scrolled_text(tab)
            text_widget.pack(side="left", fill="both", expand=True)
            scrollbar.pack(side="right", fill="y")
            self.populate_progress_tab(app, text_widget, core)
            app.finalize_readonly_text(text_widget)

        footer = ttk.Frame(app.container)
        footer.pack(fill="x", pady=(14, 0))
        ttk.Button(footer, text="Main Menu", style="Primary.TButton", command=app.show_start_screen).pack(side="left")
        if return_action is not None and return_action is not app.show_start_screen:
            ttk.Button(footer, text=return_label, command=return_action).pack(side="left", padx=(10, 0))
        ttk.Button(footer, text="Exit", command=app.root.quit).pack(side="right")

    def render_core_progress_overview_card(self, app, parent, core):
        track = self.tracks[core]
        overview = app.build_core_progress_overview(core)
        card = ttk.LabelFrame(parent, text=f"{track['label']} | {track['series_code']}", padding=14)

        overall = overview["overall"]
        if overall is None or overall["samples"] <= 0:
            readiness_text = "No rolling session history yet."
        else:
            readiness_text = (
                f"Rolling score: {app.format_percentage_value(overall['rolling_average'])} | "
                f"{overall['band']} | {overall['trend_label']} ({app.format_trend_delta(overall['delta'])})"
            )
        ttk.Label(card, text=readiness_text, style="Section.TLabel", wraplength=500, justify="left").pack(anchor="w")

        attempts_text = (
            f"Tracked sessions: {overview['history_count']} | Objective attempts: {overview['attempted_total']}"
        )
        if overview["aggregate_accuracy"] is not None:
            attempts_text += f" | Aggregate objective accuracy: {overview['aggregate_accuracy']}%"
        ttk.Label(card, text=attempts_text, style="Body.TLabel", wraplength=500, justify="left").pack(anchor="w", pady=(6, 2))

        latest = overview["latest_session"]
        if latest is not None:
            ttk.Label(
                card,
                text=(
                    f"Latest session: {app.format_progress_timestamp(latest.get('timestamp'))} | "
                    f"{latest.get('mode_label', latest.get('mode_key', 'Unknown mode'))} | "
                    f"score {app.format_percentage_value(latest.get('score_percentage'))}"
                ),
                style="Body.TLabel",
                wraplength=500,
                justify="left",
            ).pack(anchor="w", pady=2)
        else:
            ttk.Label(
                card,
                text="Latest session: none yet. Objective totals will still appear below if aggregate history exists.",
                style="Body.TLabel",
                wraplength=500,
                justify="left",
            ).pack(anchor="w", pady=2)

        weakest = overview["weakest_objective"]
        if weakest is not None:
            ttk.Label(
                card,
                text=(
                    f"Current weakest by aggregate accuracy: {weakest['objective_id']} | "
                    f"{weakest['accuracy']}% across {weakest['attempted']} attempts"
                ),
                style="Body.TLabel",
                wraplength=500,
                justify="left",
            ).pack(anchor="w", pady=2)
        else:
            ttk.Label(
                card,
                text="Current weakest by aggregate accuracy: not enough objective history yet.",
                style="Body.TLabel",
                wraplength=500,
                justify="left",
            ).pack(anchor="w", pady=2)

        ttk.Label(
            card,
            text=app.build_core_readiness_summary(core),
            style="Body.TLabel",
            wraplength=500,
            justify="left",
        ).pack(anchor="w", pady=(6, 0))
        return card

    def populate_progress_tab(self, app, text_widget, core):
        snapshot = app.build_readiness_snapshot(core)
        recent_sessions = list(reversed(app.progress_history_for_core(core, limit=self.session_trend_window)))
        weakest_accuracy = app.build_weakest_accuracy_rows(core)
        recommended_focus = app.build_recommended_focus_rows(core)
        improving_recent = app.build_most_improved_rows(core)
        needs_reps = app.build_needs_more_reps_rows(core)

        text_widget.insert("end", f"{self.tracks[core]['label']} Progress\n")
        text_widget.insert("end", f"{app.build_core_readiness_summary(core)}\n\n")

        text_widget.insert("end", "Rolling Readiness Snapshot\n")
        if snapshot and any(row["samples"] > 0 for row in snapshot):
            for row in snapshot:
                text_widget.insert(
                    "end",
                    (
                        f"- {row['label']}: {row['band']} | current {app.format_percentage_value(row['current'])} | "
                        f"rolling {row['window']} {app.format_percentage_value(row['rolling_average'])} | "
                        f"{row['trend_label']} ({app.format_trend_delta(row['delta'])}) | "
                        f"{app.trend_confidence_label(row['samples'])}\n"
                    ),
                )
                text_widget.insert("end", f"  {app.readiness_metric_explanation(row)}\n")
        else:
            text_widget.insert("end", "- No rolling session history yet for this core.\n")

        text_widget.insert("end", "\nRecent Sessions\n")
        if recent_sessions:
            for row in recent_sessions:
                text_widget.insert(
                    "end",
                    (
                        f"- {app.format_progress_timestamp(row.get('timestamp'))} | "
                        f"{row.get('mode_label', row.get('mode_key', 'Unknown mode'))} | "
                        f"score {app.format_percentage_value(row.get('score_percentage'))} | "
                        f"objective mastery {app.format_percentage_value(row.get('objective_mastery_percentage'))} | "
                        f"interactive {app.format_percentage_value(row.get('interactive_percentage'))} | "
                        f"PBQ-like {app.format_percentage_value(row.get('pbq_like_percentage'))}\n"
                    ),
                )
        else:
            text_widget.insert("end", "- No rolling session history yet.\n")

        text_widget.insert("end", "\nTop Weak Objectives\n")
        if weakest_accuracy:
            for row in weakest_accuracy:
                text_widget.insert(
                    "end",
                    f"- {row['objective_id']}: {row['accuracy']}% | attempts {row['attempted']} | {row['readiness']}\n",
                )
        else:
            text_widget.insert("end", "- No aggregate objective history yet.\n")

        text_widget.insert("end", "\nRecommended Next Focus\n")
        if recommended_focus:
            for row in recommended_focus:
                text_widget.insert(
                    "end",
                    (
                        f"- {row['objective_id']}: rolling {app.format_percentage_value(row['rolling_average'])} | "
                        f"{row['readiness_band']} | {row['confidence_label']}\n"
                        f"  {row['next_step']}\n"
                    ),
                )
        else:
            text_widget.insert("end", "- No established-focus recommendations yet.\n")

        text_widget.insert("end", "\nMost Improved\n")
        if improving_recent:
            for row in improving_recent:
                text_widget.insert(
                    "end",
                    (
                        f"- {row['objective_id']}: rolling {app.format_percentage_value(row['rolling_average'])} | "
                        f"{row['trend_label']} ({app.format_trend_delta(row['delta'])}) | {row['confidence_label']}\n"
                        f"  {row['next_step']}\n"
                    ),
                )
        else:
            text_widget.insert("end", "- No established improvements yet.\n")

        text_widget.insert("end", "\nNeeds More Reps\n")
        if needs_reps:
            for row in needs_reps:
                text_widget.insert(
                    "end",
                    (
                        f"- {row['objective_id']}: attempts {row['attempted']} | seen {row['samples']} sessions | "
                        f"{row['confidence_label']}\n"
                        f"  {row['next_step']}\n"
                    ),
                )
        else:
            text_widget.insert("end", "- Confidence is established across the sampled objectives.\n")
