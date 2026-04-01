import tkinter as tk
from tkinter import ttk


class ExamUI:
    def __init__(self, practice_passing_percent, pbq_placeholder):
        self.practice_passing_percent = practice_passing_percent
        self.pbq_placeholder = pbq_placeholder

    def show_exam_screen(self, app):
        app.clear_container()

        header = ttk.Frame(app.container)
        header.pack(fill="x", pady=(0, 12))

        left_header = ttk.Frame(header)
        left_header.pack(side="left", fill="x", expand=True)
        ttk.Label(
            left_header,
            text=f"{app.current_track['label']} | {app.current_mode['label']}",
            style="Title.TLabel",
        ).pack(anchor="w")
        ttk.Label(
            left_header,
            text=(
                f"{app.current_track['series_code']} | Practice threshold {self.practice_passing_percent}% | "
                f"Official scaled pass score {app.current_track['official_pass_score']}"
            ),
            style="Body.TLabel",
            wraplength=900,
            justify="left",
        ).pack(anchor="w", pady=(4, 0))

        right_header = ttk.Frame(header)
        right_header.pack(side="right")
        app.time_label = ttk.Label(right_header, style="Section.TLabel")
        app.time_label.pack(anchor="e")
        app.progress_label = ttk.Label(right_header, style="Meta.TLabel")
        app.progress_label.pack(anchor="e", pady=(6, 0))
        ttk.Button(
            right_header,
            text="Back to Home",
            command=app.confirm_return_home_from_exam,
        ).pack(anchor="e", pady=(10, 0))

        content = ttk.Frame(app.container)
        content.pack(fill="both", expand=True)
        content.columnconfigure(1, weight=1)
        content.rowconfigure(0, weight=1)

        nav_panel = ttk.LabelFrame(content, text="Question Palette", padding=12)
        nav_panel.grid(row=0, column=0, sticky="nsw", padx=(0, 14))
        nav_panel.columnconfigure(0, weight=1)

        app.navigator_inner = ttk.Frame(nav_panel)
        app.navigator_inner.grid(row=0, column=0, sticky="nsew")

        app.navigator_buttons = []
        for index in range(len(app.session_questions)):
            button = tk.Button(
                app.navigator_inner,
                width=4,
                relief="groove",
                command=lambda index=index: app.go_to_question(index),
            )
            button.grid(row=index // 4, column=index % 4, padx=3, pady=3, sticky="nsew")
            app.navigator_buttons.append(button)

        app.nav_summary_label = ttk.Label(nav_panel, style="Body.TLabel", wraplength=190, justify="left")
        app.nav_summary_label.grid(row=1, column=0, sticky="ew", pady=(12, 0))

        jump_frame = ttk.LabelFrame(nav_panel, text="Jump to First", padding=8)
        jump_frame.grid(row=2, column=0, sticky="ew", pady=(12, 0))
        jump_frame.columnconfigure(0, weight=1)

        app.jump_unanswered_button = ttk.Button(
            jump_frame,
            text="First Unanswered",
            command=app.go_to_first_unanswered,
        )
        app.jump_unanswered_button.grid(row=0, column=0, sticky="ew", pady=(0, 6))

        app.jump_incomplete_button = ttk.Button(
            jump_frame,
            text="First Incomplete",
            command=app.go_to_first_incomplete,
        )
        app.jump_incomplete_button.grid(row=1, column=0, sticky="ew", pady=(0, 6))

        app.jump_flagged_button = ttk.Button(
            jump_frame,
            text="First Flagged",
            command=app.go_to_first_flagged,
        )
        app.jump_flagged_button.grid(row=2, column=0, sticky="ew")

        main_panel = ttk.Frame(content)
        main_panel.grid(row=0, column=1, sticky="nsew")
        main_panel.rowconfigure(1, weight=1)
        main_panel.columnconfigure(0, weight=1)

        meta_bar = ttk.Frame(main_panel)
        meta_bar.grid(row=0, column=0, sticky="ew", pady=(0, 12))
        meta_bar.columnconfigure(0, weight=1)

        app.domain_label = ttk.Label(meta_bar, style="Meta.TLabel")
        app.domain_label.grid(row=0, column=0, sticky="w")

        app.status_label = ttk.Label(meta_bar, style="Meta.TLabel")
        app.status_label.grid(row=0, column=1, sticky="e")

        question_card = ttk.LabelFrame(main_panel, text="Question", padding=18)
        question_card.grid(row=1, column=0, sticky="nsew")
        question_card.columnconfigure(0, weight=1)

        app.question_label = ttk.Label(
            question_card,
            style="Question.TLabel",
            wraplength=800,
            justify="left",
        )
        app.question_label.grid(row=0, column=0, sticky="w", pady=(0, 10))

        app.instructions_label = ttk.Label(
            question_card,
            style="Body.TLabel",
            wraplength=800,
            justify="left",
        )
        app.instructions_label.grid(row=1, column=0, sticky="w", pady=(0, 12))

        app.interaction_frame = ttk.Frame(question_card)
        app.interaction_frame.grid(row=2, column=0, sticky="ew")

        app.review_hint = ttk.Label(
            question_card,
            style="Body.TLabel",
            wraplength=800,
            justify="left",
        )
        app.review_hint.grid(row=3, column=0, sticky="w", pady=(18, 0))

        controls = ttk.Frame(main_panel)
        controls.grid(row=2, column=0, sticky="ew", pady=(14, 0))

        ttk.Button(controls, text="Previous", command=app.previous_question).pack(side="left")
        ttk.Button(controls, text="Next", command=app.next_question).pack(side="left", padx=(8, 0))
        ttk.Button(controls, text="Clear Answer", command=app.clear_current_answer).pack(side="left", padx=(8, 0))
        app.flag_button = ttk.Button(controls, text="Flag for Review", command=app.toggle_flag)
        app.flag_button.pack(side="left", padx=(18, 0))
        ttk.Button(controls, text="View Progress", command=app.open_progress_from_exam).pack(side="right")
        ttk.Button(controls, text="Review Screen", command=app.show_review_screen).pack(side="right", padx=(0, 8))

    def load_question(self, app):
        question = app.session_questions[app.current_question]
        response = app.responses[app.current_question]

        answered_count = sum(
            1
            for index in range(len(app.responses))
            if app.is_response_complete(app.session_questions[index], app.responses[index]["selected"])
        )
        app.progress_label.config(
            text=f"Answered {answered_count}/{len(app.session_questions)} | Current {app.current_question + 1}"
        )

        meta_parts = [
            question.get("core"),
            question.get("domain"),
            question.get("objective"),
        ]
        meta_parts.append(self.question_type_label(app, question))
        app.domain_label.config(text=" | ".join(part for part in meta_parts if part))
        app.status_label.config(text=app.status_text(app.current_question))
        app.question_label.config(text=question["question"])
        app.instructions_label.config(text=self.question_instructions(app, question))
        app.review_hint.config(
            text=(
                "Answers save as you change them. You can clear an answer, flag a question, and review "
                "the whole exam before submission."
            )
        )
        self.render_question_inputs(app, question, response["selected"])

        app.flag_button.config(
            text="Unflag Question" if app.current_question in app.flagged_questions else "Flag for Review"
        )
        app.refresh_navigator()

    def question_type_label(self, app, question):
        question_type = question.get("question_type", "multiple_choice")
        if question_type == "multiple_response":
            return "Multiple-response item"
        if question_type == "pbq_match":
            return "Performance-based item"
        if question_type == "terminal_sim":
            if question.get("terminal_actions") and not app.terminal_has_final_choice(question):
                return "Stateful terminal lab"
            if question.get("terminal_actions"):
                return "Stateful terminal simulation"
            if not app.terminal_has_final_choice(question):
                return "Terminal lab"
            return "Terminal simulation"
        if question_type == "pbq_style":
            return "PBQ-style scenario"
        return "Single-response item"

    def question_instructions(self, app, question):
        question_type = question.get("question_type", "multiple_choice")
        if question_type == "multiple_response":
            selection_count = question.get("selection_count")
            return f"Select {selection_count} answers." if selection_count else "Select all that apply."
        if question_type == "pbq_match":
            return "Complete each row by choosing the best match."
        if question_type == "terminal_sim":
            if not app.terminal_has_final_choice(question):
                if question.get("terminal_actions"):
                    return "Use the simulated terminal to inspect and change the system state until the task objective is complete."
                return "Use the simulated terminal to inspect the system until the task objective is complete."
            if question.get("terminal_actions"):
                return "Use the simulated terminal to inspect and change the system state, then choose the best answer."
            return "Use the simulated terminal to inspect the system, then choose the best answer."
        return "Select the best answer."

    def render_question_inputs(self, app, question, selected):
        for child in app.interaction_frame.winfo_children():
            child.destroy()

        app.single_answer_var = None
        app.multi_answer_vars = []
        app.pbq_answer_vars = []
        app.terminal_command_var = None
        app.terminal_final_var = None
        app.terminal_output = None
        app.terminal_prompt_label = None
        app.terminal_status_label = None
        app.answer_widgets = []

        question_type = question.get("question_type", "multiple_choice")

        if question_type in ("multiple_choice", "pbq_style"):
            app.single_answer_var = tk.IntVar(value=-1 if selected is None else selected)
            for index, option in enumerate(question["options"]):
                button = ttk.Radiobutton(
                    app.interaction_frame,
                    text=option,
                    variable=app.single_answer_var,
                    value=index,
                    command=app.record_current_answer,
                )
                button.pack(fill="x", anchor="w", pady=6)
                app.answer_widgets.append(button)
            return

        if question_type == "multiple_response":
            selected_set = set(selected or [])
            for index, option in enumerate(question["options"]):
                variable = tk.BooleanVar(value=index in selected_set)
                button = ttk.Checkbutton(
                    app.interaction_frame,
                    text=option,
                    variable=variable,
                    command=app.record_current_answer,
                )
                button.pack(fill="x", anchor="w", pady=6)
                app.multi_answer_vars.append(variable)
                app.answer_widgets.append(button)
            return

        if question_type == "pbq_match":
            selected_values = selected or [self.pbq_placeholder] * len(question["prompts"])
            for index, prompt in enumerate(question["prompts"]):
                row = ttk.Frame(app.interaction_frame)
                row.pack(fill="x", pady=6)
                row.columnconfigure(1, weight=1)

                ttk.Label(row, text=prompt, style="Body.TLabel").grid(row=0, column=0, sticky="w", padx=(0, 12))
                variable = tk.StringVar(
                    value=selected_values[index] if index < len(selected_values) else self.pbq_placeholder
                )
                combo = ttk.Combobox(
                    row,
                    state="readonly",
                    textvariable=variable,
                    values=[self.pbq_placeholder] + question["choices"],
                )
                combo.grid(row=0, column=1, sticky="ew")
                combo.bind("<<ComboboxSelected>>", app.on_pbq_selection)
                app.pbq_answer_vars.append(variable)
                app.answer_widgets.append(combo)
            return

        if question_type == "terminal_sim":
            selected_data = selected if isinstance(selected, dict) else {}
            intro_text = question.get(
                "terminal_intro",
                "Use Windows diagnostic commands to gather evidence, then choose the best conclusion.",
            )
            ttk.Label(
                app.interaction_frame,
                text=intro_text,
                style="Body.TLabel",
                wraplength=780,
                justify="left",
            ).pack(anchor="w", pady=(0, 10))

            terminal_frame = ttk.LabelFrame(app.interaction_frame, text="Simulated Terminal", padding=10)
            terminal_frame.pack(fill="both", expand=True, pady=(0, 12))

            app.terminal_output = tk.Text(
                terminal_frame,
                height=14,
                wrap="word",
                font=("Consolas", 10),
                bg="#08140d",
                fg="#d1fae5",
                insertbackground="#d1fae5",
                relief="flat",
            )
            app.terminal_output.pack(fill="both", expand=True)

            command_row = ttk.Frame(app.interaction_frame)
            command_row.pack(fill="x", pady=(0, 12))
            app.terminal_prompt_label = ttk.Label(
                command_row,
                text=question.get("terminal_prompt", "C:\\>"),
                style="Body.TLabel",
            )
            app.terminal_prompt_label.pack(side="left", padx=(0, 8))

            app.terminal_command_var = tk.StringVar()
            command_entry = tk.Entry(
                command_row,
                textvariable=app.terminal_command_var,
                font=("Consolas", 10),
                relief="solid",
                bd=1,
            )
            command_entry.pack(side="left", fill="x", expand=True)
            command_entry.bind("<Return>", app.run_terminal_command)
            ttk.Button(command_row, text="Run Command", command=app.run_terminal_command).pack(side="left", padx=(8, 0))

            if question.get("required_terminal_state"):
                objective_frame = ttk.LabelFrame(app.interaction_frame, text="Task Objective", padding=10)
                objective_frame.pack(fill="x", pady=(0, 12))
                ttk.Label(
                    objective_frame,
                    text=question.get(
                        "terminal_outcome",
                        "Leave the system in the expected state before moving on.",
                    ),
                    style="Body.TLabel",
                    wraplength=780,
                    justify="left",
                ).pack(anchor="w")
                app.terminal_status_label = ttk.Label(objective_frame, style="Meta.TLabel")
                app.terminal_status_label.pack(anchor="w", pady=(8, 0))

            if app.terminal_has_final_choice(question):
                ttk.Label(
                    app.interaction_frame,
                    text="Best conclusion or next action:",
                    style="Section.TLabel",
                ).pack(anchor="w", pady=(6, 6))

                final_choice = selected_data.get("final_choice") if isinstance(selected_data, dict) else None
                app.terminal_final_var = tk.IntVar(value=-1 if final_choice is None else final_choice)
                for index, option in enumerate(question["options"]):
                    button = ttk.Radiobutton(
                        app.interaction_frame,
                        text=option,
                        variable=app.terminal_final_var,
                        value=index,
                        command=app.record_current_answer,
                    )
                    button.pack(fill="x", anchor="w", pady=6)
                    app.answer_widgets.append(button)

            self.render_terminal_history(app, question, selected_data)
            command_entry.focus_set()
            return

    def render_terminal_history(self, app, question, selected):
        if app.terminal_output is None:
            return

        banner = question.get(
            "terminal_banner",
            "Microsoft Windows [Version 10.0.19045.4046]\n(c) Microsoft Corporation. All rights reserved.",
        )
        transcript, state = app.simulate_terminal_session(question, selected)

        app.terminal_output.config(state="normal")
        app.terminal_output.delete("1.0", "end")
        app.terminal_output.insert("end", f"{banner}\n\n")
        for prompt_text, raw_command, output in transcript:
            app.terminal_output.insert("end", f"{prompt_text} {raw_command}\n")
            if output:
                app.terminal_output.insert("end", f"{output}\n")
            app.terminal_output.insert("end", "\n")
        app.terminal_output.config(state="disabled")
        app.terminal_output.see("end")
        if app.terminal_prompt_label is not None:
            app.terminal_prompt_label.config(text=app.terminal_prompt_for_state(question, state))
        if app.terminal_status_label is not None:
            app.terminal_status_label.config(text=app.terminal_task_status_text(question, selected))

    def show_review_screen(self, app):
        unanswered = [index + 1 for index, item in enumerate(app.responses) if item["selected"] is None]
        incomplete = [
            index + 1
            for index, question in enumerate(app.session_questions)
            if app.responses[index]["selected"] is not None
            and not app.is_response_complete(question, app.responses[index]["selected"])
        ]
        flagged = [index + 1 for index in sorted(app.flagged_questions)]

        review_window = tk.Toplevel(app.root)
        review_window.title("Exam Review")
        review_window.geometry("560x460")
        review_window.transient(app.root)
        review_window.grab_set()

        frame = ttk.Frame(review_window, padding=16)
        frame.pack(fill="both", expand=True)

        ttk.Label(frame, text="Review Before Submission", style="Section.TLabel").pack(anchor="w")
        ttk.Label(
            frame,
            text=(
                f"Answered: {len(app.responses) - len(unanswered)}/{len(app.responses)} | "
                f"Incomplete: {len(incomplete)} | Flagged: {len(flagged)} | Track: {app.current_track['series_code']}"
            ),
            style="Body.TLabel",
        ).pack(anchor="w", pady=(8, 12))

        ttk.Label(
            frame,
            text=(
                "Use the quick jump buttons to go back to the first question that still needs attention "
                "before you submit."
            ),
            style="Body.TLabel",
            wraplength=500,
            justify="left",
        ).pack(anchor="w", pady=(0, 10))

        jump_buttons = ttk.Frame(frame)
        jump_buttons.pack(fill="x", pady=(0, 12))
        ttk.Button(
            jump_buttons,
            text=f"Go to First Unanswered ({len(unanswered)})",
            command=lambda: app.jump_from_review_window(review_window, app.go_to_first_unanswered),
            state="normal" if unanswered else "disabled",
        ).pack(side="left")
        ttk.Button(
            jump_buttons,
            text=f"Go to First Incomplete ({len(incomplete)})",
            command=lambda: app.jump_from_review_window(review_window, app.go_to_first_incomplete),
            state="normal" if incomplete else "disabled",
        ).pack(side="left", padx=(8, 0))
        ttk.Button(
            jump_buttons,
            text=f"Go to First Flagged ({len(flagged)})",
            command=lambda: app.jump_from_review_window(review_window, app.go_to_first_flagged),
            state="normal" if flagged else "disabled",
        ).pack(side="left", padx=(8, 0))

        review_text_frame = ttk.Frame(frame)
        review_text_frame.pack(fill="both", expand=True)

        review_text, review_scrollbar = app.create_readonly_scrolled_text(review_text_frame, height=15)
        review_text.pack(side="left", fill="both", expand=True)
        review_scrollbar.pack(side="right", fill="y")

        unanswered_text = ", ".join(str(number) for number in unanswered) if unanswered else "None"
        flagged_text = ", ".join(str(number) for number in flagged) if flagged else "None"
        review_text.insert(
            "end",
            (
                "Needs attention summary:\n\n"
                f"Unanswered questions: {unanswered_text}\n\n"
                f"Incomplete advanced items: {', '.join(str(number) for number in incomplete) if incomplete else 'None'}\n\n"
                f"Flagged questions: {flagged_text}\n\n"
                "Use the jump buttons above to go directly back to those questions, or submit the session now."
            ),
        )
        app.finalize_readonly_text(review_text)

        buttons = ttk.Frame(frame)
        buttons.pack(fill="x", pady=(12, 0))

        ttk.Button(
            buttons,
            text="Back to Home",
            command=lambda: app.jump_from_review_window(review_window, app.confirm_return_home_from_exam),
        ).pack(side="left")
        ttk.Button(buttons, text="Keep Reviewing", command=review_window.destroy).pack(side="left", padx=(8, 0))
        ttk.Button(
            buttons,
            text="Submit Exam",
            style="Primary.TButton",
            command=lambda: app.submit_from_review(review_window),
        ).pack(side="right")
