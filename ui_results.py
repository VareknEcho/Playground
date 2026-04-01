from tkinter import ttk


class ResultsUI:
    def __init__(self, practice_passing_percent, session_trend_window):
        self.practice_passing_percent = practice_passing_percent
        self.session_trend_window = session_trend_window

    def question_option_rationales(self, question):
        rationales = question.get("option_rationales")
        options = question.get("options")
        if not isinstance(rationales, list) or not isinstance(options, list):
            return None
        if len(rationales) != len(options):
            return None
        return rationales

    def review_wrong_answer_feedback(self, question, selected):
        rationales = self.question_option_rationales(question)
        if rationales is None or selected is None:
            return None

        question_type = question.get("question_type", "multiple_choice")
        if question_type in ("multiple_choice", "pbq_style"):
            if not isinstance(selected, int) or selected == question.get("answer"):
                return None
            if selected < 0 or selected >= len(rationales):
                return None
            rationale = rationales[selected]
            if not isinstance(rationale, str) or not rationale.strip():
                return None
            return rationale

        if question_type == "multiple_response":
            if not isinstance(selected, list):
                return None
            selected_set = {index for index in selected if isinstance(index, int)}
            correct_set = {
                index for index in question.get("answer", []) if isinstance(index, int)
            }
            notes = []
            for index in sorted(selected_set - correct_set):
                if 0 <= index < len(question["options"]):
                    rationale = rationales[index]
                    if isinstance(rationale, str) and rationale.strip():
                        notes.append(f'Selected "{question["options"][index]}": {rationale}')
            for index in sorted(correct_set - selected_set):
                if 0 <= index < len(question["options"]):
                    rationale = rationales[index]
                    if isinstance(rationale, str) and rationale.strip():
                        notes.append(f'Missed "{question["options"][index]}": {rationale}')
            return "\n".join(notes) if notes else None

        return None

    def review_key_clue(self, question):
        key_clue = question.get("key_clue")
        if isinstance(key_clue, str) and key_clue.strip():
            return key_clue.strip()
        return None

    def show_results(self, app, score):
        app.last_results_score = score
        app.results_review_text = None
        app.results_review_positions = {}
        app.results_question_positions = {}
        app.results_session_objective_ids = {
            question.get("objective_id")
            for question in app.session_questions
            if question.get("objective_id")
        }
        app.review_jump_objective_id = None
        app.review_jump_match_index = 0
        app.review_jump_summary_label = None
        app.review_jump_prev_button = None
        app.review_jump_next_button = None
        question_count = len(app.session_questions)
        points_available = float(question_count)
        percentage = round((score / points_available) * 100) if points_available else 0
        answered_count = sum(
            1
            for index, question in enumerate(app.session_questions)
            if app.is_response_complete(question, app.responses[index]["selected"])
        )

        app.clear_container()

        ttk.Label(app.container, text="Session Results", style="Title.TLabel").pack(anchor="w")
        ttk.Label(
            app.container,
            text=(
                f"{app.current_track['label']} | {app.current_track['series_code']} | {app.current_mode['label']} | "
                f"Score: {app.format_points(score)}/{app.format_points(points_available)} pts ({percentage}%) | "
                f"Completed: {answered_count}/{question_count}"
            ),
            style="Section.TLabel",
            wraplength=1140,
            justify="left",
        ).pack(anchor="w", pady=(10, 8))

        status_text = (
            f"Practice threshold met at {percentage}%. Official exam scaled pass score target: {app.current_track['official_pass_score']}."
            if percentage >= self.practice_passing_percent
            else (
                f"Below the {self.practice_passing_percent}% practice threshold. Review weak domains and flagged questions. "
                f"Official exam scaled pass score target: {app.current_track['official_pass_score']}."
            )
        )
        ttk.Label(
            app.container,
            text=status_text,
            style="Body.TLabel",
            wraplength=1100,
            justify="left",
        ).pack(anchor="w")

        actions_bar = ttk.Frame(app.container)
        actions_bar.pack(fill="x", pady=(12, 14))
        ttk.Button(actions_bar, text="Back to Home", command=app.show_start_screen).pack(side="left")
        ttk.Button(
            actions_bar,
            text="Start New Session",
            style="Primary.TButton",
            command=app.show_start_screen,
        ).pack(side="left", padx=(10, 0))
        ttk.Button(actions_bar, text="View Progress", command=app.open_progress_from_results).pack(side="left", padx=(10, 0))

        summary = ttk.Frame(app.container)
        summary.pack(fill="x", pady=(18, 12))
        summary.columnconfigure(0, weight=1)
        summary.columnconfigure(1, weight=1)

        domain_frame = ttk.LabelFrame(summary, text="Domain Breakdown", padding=14)
        domain_frame.grid(row=0, column=0, sticky="nsew", padx=(0, 10))

        domain_stats = {}
        for index, question in enumerate(app.session_questions):
            domain = question["domain"]
            domain_stats.setdefault(domain, {"points": 0.0, "total": 0})
            domain_stats[domain]["total"] += 1
            domain_stats[domain]["points"] += app.responses[index]["points"]

        for domain, target_weight in app.current_track["weights"].items():
            stats = domain_stats.get(domain, {"points": 0.0, "total": 0})
            if stats["total"] == 0:
                domain_text = f"{domain}: target {target_weight}% | not sampled in this session"
            else:
                domain_score = round((stats["points"] / stats["total"]) * 100)
                session_share = round((stats["total"] / question_count) * 100)
                domain_text = (
                    f"{domain}: {app.format_points(stats['points'])}/{stats['total']} pts ({domain_score}%) | "
                    f"session share {session_share}% | target {target_weight}%"
                )
            ttk.Label(domain_frame, text=domain_text, style="Body.TLabel", wraplength=520, justify="left").pack(anchor="w", pady=2)

        metrics_frame = ttk.LabelFrame(summary, text="Session Metrics", padding=14)
        metrics_frame.grid(row=0, column=1, sticky="nsew")

        unanswered = sum(1 for item in app.responses if item["selected"] is None)
        incomplete = sum(
            1
            for index, question in enumerate(app.session_questions)
            if app.responses[index]["selected"] is not None
            and not app.is_response_complete(question, app.responses[index]["selected"])
        )
        advanced_total = sum(
            1
            for question in app.session_questions
            if question.get("question_type") != "multiple_choice"
        )
        full_credit_questions = []
        partial_credit_questions = []
        incorrect_questions = []
        for index, response in enumerate(app.responses, start=1):
            if response["points"] >= 0.999:
                full_credit_questions.append(index)
            elif response["points"] > 0:
                partial_credit_questions.append(index)
            else:
                incorrect_questions.append(index)
        difficulty_stats = {"easy": 0, "medium": 0, "hard": 0}
        for question in app.session_questions:
            difficulty_stats[app.normalize_question_difficulty(question.get("difficulty"))] += 1
        ttk.Label(metrics_frame, text=f"Flagged at submit: {len(app.flagged_questions)}", style="Body.TLabel").pack(anchor="w", pady=2)
        ttk.Label(metrics_frame, text=f"Unanswered at submit: {unanswered}", style="Body.TLabel").pack(anchor="w", pady=2)
        ttk.Label(metrics_frame, text=f"Incomplete advanced items: {incomplete}", style="Body.TLabel").pack(anchor="w", pady=2)
        ttk.Label(metrics_frame, text=f"Advanced items in session: {advanced_total}", style="Body.TLabel").pack(anchor="w", pady=2)
        ttk.Label(
            metrics_frame,
            text=(
                f"Difficulty mix: easy {difficulty_stats['easy']} | "
                f"medium {difficulty_stats['medium']} | hard {difficulty_stats['hard']}"
            ),
            style="Body.TLabel",
            wraplength=520,
            justify="left",
        ).pack(anchor="w", pady=2)
        ttk.Label(
            metrics_frame,
            text=f"Session timing: {app.current_mode['minutes']} minutes | official exam limit {app.current_track['official_time_limit']} minutes",
            style="Body.TLabel",
            wraplength=520,
            justify="left",
        ).pack(anchor="w", pady=2)

        review_guide = ttk.LabelFrame(app.container, text="How to Review This Session", padding=12)
        review_guide.pack(fill="x", pady=(0, 12))
        ttk.Label(
            review_guide,
            text=(
                f"Incorrect or zero-credit questions: {len(incorrect_questions)} | "
                f"Partial-credit questions: {len(partial_credit_questions)} | "
                f"Full-credit questions: {len(full_credit_questions)}"
            ),
            style="Section.TLabel",
            wraplength=1100,
            justify="left",
        ).pack(anchor="w")
        ttk.Label(
            review_guide,
            text=(
                "Detailed Review below shows, for each question, your answer, the best answer, why the best answer was correct, "
                "and, when available, why your wrong choice missed the mark. "
                "Click an objective in Objective Breakdown or Adaptive Signals to jump straight to matching review items."
            ),
            style="Body.TLabel",
            wraplength=1100,
            justify="left",
        ).pack(anchor="w", pady=(6, 4))
        ttk.Label(
            review_guide,
            text=(
                f"Question numbers to revisit first: "
                f"incorrect {', '.join(str(number) for number in incorrect_questions) if incorrect_questions else 'none'} | "
                f"partial {', '.join(str(number) for number in partial_credit_questions) if partial_credit_questions else 'none'} | "
                f"flagged {', '.join(str(number + 1) for number in sorted(app.flagged_questions)) if app.flagged_questions else 'none'}"
            ),
            style="Body.TLabel",
            wraplength=1100,
            justify="left",
        ).pack(anchor="w")

        missed_review = ttk.LabelFrame(app.container, text="Why You Missed It", padding=12)
        missed_review.pack(fill="x", pady=(0, 12))
        if incorrect_questions or partial_credit_questions:
            ttk.Label(
                missed_review,
                text=(
                    "Use these shortcuts to jump directly into the missed-question review below. "
                    "Each review entry shows your answer, the best answer, why the best answer was correct, "
                    "and, when available, why your answer missed."
                ),
                style="Body.TLabel",
                wraplength=1100,
                justify="left",
            ).pack(anchor="w", pady=(0, 8))
            jump_row = ttk.Frame(missed_review)
            jump_row.pack(fill="x")
            first_incorrect = incorrect_questions[0] if incorrect_questions else None
            first_partial = partial_credit_questions[0] if partial_credit_questions else None
            ttk.Button(
                jump_row,
                text="Jump to First Incorrect",
                command=(
                    (lambda question_number=first_incorrect: app.jump_to_review_question(
                        question_number,
                        f"Incorrect question {question_number} | Why you missed it",
                    ))
                    if first_incorrect is not None
                    else None
                ),
                state="normal" if first_incorrect is not None else "disabled",
            ).pack(side="left")
            ttk.Button(
                jump_row,
                text="Jump to First Partial",
                command=(
                    (lambda question_number=first_partial: app.jump_to_review_question(
                        question_number,
                        f"Partial-credit question {question_number} | Review the missed parts",
                    ))
                    if first_partial is not None
                    else None
                ),
                state="normal" if first_partial is not None else "disabled",
            ).pack(side="left", padx=(10, 0))
            ttk.Label(
                jump_row,
                text=(
                    f"Incorrect: {', '.join(str(number) for number in incorrect_questions) if incorrect_questions else 'none'} | "
                    f"Partial: {', '.join(str(number) for number in partial_credit_questions) if partial_credit_questions else 'none'}"
                ),
                style="Body.TLabel",
                wraplength=700,
                justify="left",
            ).pack(side="left", padx=(16, 0))
        else:
            ttk.Label(
                missed_review,
                text=(
                    "No missed questions this session. The Detailed Review below is still available if you want to inspect each answer."
                ),
                style="Body.TLabel",
                wraplength=1100,
                justify="left",
            ).pack(anchor="w")

        objective_summary = ttk.Frame(app.container)
        objective_summary.pack(fill="x", pady=(0, 12))
        objective_summary.columnconfigure(0, weight=3)
        objective_summary.columnconfigure(1, weight=2)

        objective_frame = ttk.LabelFrame(objective_summary, text="Objective Breakdown", padding=12)
        objective_frame.grid(row=0, column=0, sticky="nsew", padx=(0, 10))

        objective_text, objective_scrollbar = app.create_readonly_scrolled_text(objective_frame, height=12)
        objective_text.pack(side="left", fill="both", expand=True)
        objective_scrollbar.pack(side="right", fill="y")

        objective_trend_rows = app.build_objective_trend_rows(app.current_track["core"])
        objective_trend_lookup = {row["objective"]: row for row in objective_trend_rows}
        for row in app.build_session_objective_stats():
            difficulty_parts = [
                f"{level} {row['difficulties'][level]}"
                for level in ("easy", "medium", "hard")
                if row["difficulties"][level]
            ]
            difficulty_text = ", ".join(difficulty_parts) if difficulty_parts else "none"
            trend = objective_trend_lookup.get(row["objective"])
            if trend is None:
                trend_text = "Rolling history: n/a"
            else:
                trend_text = (
                    f"Rolling {self.session_trend_window}: {app.format_percentage_value(trend['rolling_average'])} | "
                    f"{trend['readiness_band']} | {trend['trend_label']} ({app.format_trend_delta(trend['delta'])}) | "
                    f"seen {trend['samples']} sessions"
                )
            block_start = objective_text.index("end-1c")
            objective_text.insert(
                "end",
                (
                    f"{row['objective_id']} | {row['objective_title']}\n"
                    f"   {app.format_points(row['points'])}/{row['total']} pts ({row['percentage']}%) | "
                    f"{row['readiness']} | interactive {row['interactive']} | {difficulty_text}\n"
                    f"   {trend_text}\n\n"
                ),
            )
            block_end = objective_text.index("end-1c")
            tag_name = f"objective_link_{row['objective_id'].replace(' ', '_').replace('.', '_')}"
            objective_text.tag_add(tag_name, block_start, block_end)
            objective_text.tag_config(tag_name, foreground="#1d4ed8", underline=1)
            objective_text.tag_bind(tag_name, "<Button-1>", lambda _event, target=row["objective_id"]: app.jump_to_review_objective(target))
            objective_text.tag_bind(tag_name, "<Enter>", lambda _event, widget=objective_text: widget.config(cursor="hand2"))
            objective_text.tag_bind(tag_name, "<Leave>", lambda _event, widget=objective_text: widget.config(cursor="arrow"))
        app.finalize_readonly_text(objective_text)

        signals_frame = ttk.LabelFrame(objective_summary, text="Adaptive Signals", padding=12)
        signals_frame.grid(row=0, column=1, sticky="nsew")

        readiness_snapshot = app.build_readiness_snapshot(app.current_track["core"])
        recommended_focus = app.build_recommended_focus_rows(app.current_track["core"])
        improving_recent = app.build_most_improved_rows(app.current_track["core"])
        needs_reps = app.build_needs_more_reps_rows(app.current_track["core"])

        ttk.Label(signals_frame, text="Readiness Summary", style="Section.TLabel").pack(anchor="w")
        ttk.Label(
            signals_frame,
            text=app.build_core_readiness_summary(app.current_track["core"]),
            style="Body.TLabel",
            wraplength=360,
            justify="left",
        ).pack(anchor="w", pady=(0, 8))

        ttk.Label(signals_frame, text="Readiness Snapshot", style="Section.TLabel").pack(anchor="w")
        ttk.Label(
            signals_frame,
            text=f"Rolling window: last {self.session_trend_window} {app.current_track['core']} sessions.",
            style="Body.TLabel",
            wraplength=360,
            justify="left",
        ).pack(anchor="w", pady=(0, 4))
        for metric in readiness_snapshot:
            ttk.Label(
                signals_frame,
                text=(
                    f"{metric['label']}: {metric['band']} | current {app.format_percentage_value(metric['current'])} | "
                    f"rolling {metric['window']} {app.format_percentage_value(metric['rolling_average'])} | "
                    f"{metric['trend_label']} ({app.format_trend_delta(metric['delta'])}) | "
                    f"{app.trend_confidence_label(metric['samples'])}"
                ),
                style="Body.TLabel",
                wraplength=360,
                justify="left",
            ).pack(anchor="w", pady=1)
            ttk.Label(
                signals_frame,
                text=app.readiness_metric_explanation(metric),
                style="Body.TLabel",
                wraplength=360,
                justify="left",
            ).pack(anchor="w", pady=(0, 1))

        ttk.Label(signals_frame, text="Recommended Next Focus", style="Section.TLabel").pack(anchor="w", pady=(10, 0))
        if recommended_focus:
            for row in recommended_focus:
                app.make_results_link_label(
                    signals_frame,
                    (
                        f"{row['objective_id']}: rolling {app.format_percentage_value(row['rolling_average'])} | "
                        f"{row['readiness_band']} | {row['confidence_label']}"
                    ),
                    row["objective_id"],
                )
                ttk.Label(
                    signals_frame,
                    text=row["next_step"],
                    style="Body.TLabel",
                    wraplength=360,
                    justify="left",
                ).pack(anchor="w", pady=(0, 1))
        else:
            ttk.Label(signals_frame, text="No objective trend history yet.", style="Body.TLabel").pack(anchor="w", pady=1)

        ttk.Label(signals_frame, text="Most Improved", style="Section.TLabel").pack(anchor="w", pady=(10, 0))
        if improving_recent:
            for row in improving_recent:
                app.make_results_link_label(
                    signals_frame,
                    (
                        f"{row['objective_id']}: rolling {app.format_percentage_value(row['rolling_average'])} | "
                        f"{row['trend_label']} ({app.format_trend_delta(row['delta'])}) | {row['confidence_label']}"
                    ),
                    row["objective_id"],
                )
                ttk.Label(
                    signals_frame,
                    text=row["next_step"],
                    style="Body.TLabel",
                    wraplength=360,
                    justify="left",
                ).pack(anchor="w", pady=(0, 1))
        else:
            ttk.Label(signals_frame, text="Not enough objective history yet.", style="Body.TLabel").pack(anchor="w", pady=1)

        ttk.Label(signals_frame, text="Needs More Reps", style="Section.TLabel").pack(anchor="w", pady=(10, 0))
        if needs_reps:
            for row in needs_reps:
                app.make_results_link_label(
                    signals_frame,
                    (
                        f"{row['objective_id']}: attempts {row['attempted']} | seen {row['samples']} sessions | "
                        f"{row['confidence_label']}"
                    ),
                    row["objective_id"],
                )
                ttk.Label(
                    signals_frame,
                    text=row["next_step"],
                    style="Body.TLabel",
                    wraplength=360,
                    justify="left",
                ).pack(anchor="w", pady=(0, 1))
        else:
            ttk.Label(signals_frame, text="Confidence is established across the sampled objectives.", style="Body.TLabel").pack(anchor="w", pady=1)

        review_frame = ttk.LabelFrame(app.container, text="Detailed Review and Why You Missed It", padding=12)
        review_frame.pack(fill="both", expand=True)

        review_controls = ttk.Frame(review_frame)
        review_controls.pack(fill="x", pady=(0, 8))
        ttk.Label(review_controls, text="Review Jump", style="Section.TLabel").pack(side="left")
        app.review_jump_summary_label = ttk.Label(
            review_controls,
            text=(
                "Detailed Review shows your answer, the best answer, why it was correct, and any extra clue or wrong-answer coaching the item provides. "
                "Click an objective above to jump to matching review items."
            ),
            style="Body.TLabel",
            wraplength=700,
            justify="left",
        )
        app.review_jump_summary_label.pack(side="left", padx=(12, 0), fill="x", expand=True)
        app.review_jump_prev_button = ttk.Button(
            review_controls,
            text="Previous Match",
            command=lambda: app.step_review_match(-1),
            state="disabled",
        )
        app.review_jump_prev_button.pack(side="right")
        app.review_jump_next_button = ttk.Button(
            review_controls,
            text="Next Match",
            command=lambda: app.step_review_match(1),
            state="disabled",
        )
        app.review_jump_next_button.pack(side="right", padx=(0, 8))

        review_body = ttk.Frame(review_frame)
        review_body.pack(fill="both", expand=True)

        review_text, scrollbar = app.create_readonly_scrolled_text(review_body)
        review_text.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        review_text.tag_config("review_active_match", background="#fff3bf")
        review_text.tag_config("review_status_correct", foreground="#166534")
        review_text.tag_config("review_status_partial", foreground="#92400e")
        review_text.tag_config("review_status_incorrect", foreground="#b91c1c")
        app.results_review_text = review_text

        for index, question in enumerate(app.session_questions, start=1):
            response = app.responses[index - 1]
            if response["points"] >= 0.999:
                result_text = "Full credit"
                result_tag = "review_status_correct"
            elif response["points"] > 0:
                result_text = f"Partial credit ({app.format_points(response['points'])} pts)"
                result_tag = "review_status_partial"
            else:
                result_text = "Incorrect"
                result_tag = "review_status_incorrect"
            flagged_text = "Yes" if (index - 1) in app.flagged_questions else "No"
            start_index = review_text.index("end-1c")
            review_text.insert(
                "end",
                f"{index}. [{question.get('core', 'Unknown Core')}] [{question['domain']}] [{app.question_type_label(question)}]\n"
            )
            review_text.insert("end", f"   Objective: {question.get('objective', 'Not set')}\n")
            review_text.insert("end", f"   Question:\n   {question['question']}\n")
            status_start = review_text.index("end-1c")
            review_text.insert("end", f"   Status: {result_text}\n")
            status_end = review_text.index("end-1c")
            review_text.tag_add(result_tag, status_start, status_end)
            review_text.insert("end", f"   Your answer:\n{app.format_selected_answer(question, response['selected'])}\n")
            review_text.insert("end", f"   Best answer:\n{app.format_correct_answer(question)}\n")
            review_text.insert("end", f"   Why the best answer was correct:\n{question['explanation']}\n")
            wrong_answer_feedback = self.review_wrong_answer_feedback(question, response["selected"])
            if wrong_answer_feedback and response["points"] < 0.999:
                review_text.insert("end", f"   Why your answer missed:\n{wrong_answer_feedback}\n")
            key_clue = self.review_key_clue(question)
            if key_clue:
                review_text.insert("end", f"   Key clue to notice next time:\n{key_clue}\n")
            review_text.insert("end", f"   Flagged during exam: {flagged_text}\n\n")
            end_index = review_text.index("end-1c")
            app.register_review_match(question.get("objective_id"), start_index, end_index, index)
            app.register_review_question(index, start_index, end_index)

        app.finalize_readonly_text(review_text)

        footer = ttk.Frame(app.container)
        footer.pack(fill="x", pady=(14, 0))
        ttk.Button(footer, text="Back to Home", command=app.show_start_screen).pack(side="left")
        ttk.Button(footer, text="Start New Session", style="Primary.TButton", command=app.show_start_screen).pack(side="left", padx=(10, 0))
        ttk.Button(footer, text="View Progress", command=app.open_progress_from_results).pack(side="left", padx=(10, 0))
        ttk.Button(footer, text="Exit", command=app.root.quit).pack(side="right")
