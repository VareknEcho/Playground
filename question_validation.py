class QuestionBankValidationError(ValueError):
    def __init__(self, errors):
        self.errors = list(errors)
        preview = "\n".join(f"- {error}" for error in self.errors[:20])
        suffix = ""
        if len(self.errors) > 20:
            suffix = f"\n- ... and {len(self.errors) - 20} more"
        super().__init__(
            f"Question bank validation failed with {len(self.errors)} error(s):\n{preview}{suffix}"
        )


QUESTION_TYPES = {"multiple_choice", "multiple_response", "pbq_match", "pbq_style", "terminal_sim"}


def non_empty_string(value):
    return isinstance(value, str) and bool(value.strip())


def question_context(question, index):
    objective_id = question.get("objective_id")
    prompt = question.get("question")
    prompt_preview = prompt.strip().replace("\n", " ")[:80] if isinstance(prompt, str) else "missing prompt"
    if non_empty_string(objective_id):
        return f"Question {index + 1} [{objective_id}] {prompt_preview!r}"
    return f"Question {index + 1} {prompt_preview!r}"


def validate_string_list(context, field_name, values):
    errors = []
    if not isinstance(values, list) or not values:
        return [f"{context}: {field_name} must be a non-empty list."]
    for index, value in enumerate(values):
        if not non_empty_string(value):
            errors.append(f"{context}: {field_name}[{index}] must be a non-empty string.")
    return errors


def validate_option_block(context, question):
    errors = validate_string_list(context, "options", question.get("options"))
    if errors:
        return errors
    answer = question.get("answer")
    if not isinstance(answer, int):
        errors.append(f"{context}: answer must be an integer option index.")
    else:
        options = question.get("options") or []
        if answer < 0 or answer >= len(options):
            errors.append(f"{context}: answer index {answer} is out of bounds for {len(options)} options.")
    return errors


def validate_multiple_response(context, question):
    errors = validate_string_list(context, "options", question.get("options"))
    answer = question.get("answer")
    if not isinstance(answer, list) or not answer:
        errors.append(f"{context}: answer must be a non-empty list of option indexes.")
    else:
        if not all(isinstance(item, int) for item in answer):
            errors.append(f"{context}: answer must contain only integer option indexes.")
        if len(set(answer)) != len(answer):
            errors.append(f"{context}: answer indexes must be unique.")
        options = question.get("options") if isinstance(question.get("options"), list) else []
        for item in answer:
            if isinstance(item, int) and (item < 0 or item >= len(options)):
                errors.append(f"{context}: answer index {item} is out of bounds for {len(options)} options.")
    selection_count = question.get("selection_count")
    if not isinstance(selection_count, int) or selection_count <= 0:
        errors.append(f"{context}: selection_count must be a positive integer.")
    elif isinstance(answer, list) and len(answer) != selection_count:
        errors.append(
            f"{context}: selection_count={selection_count} does not match answer length {len(answer)}."
        )
    return errors


def validate_pbq_match(context, question):
    errors = []
    prompts = question.get("prompts")
    choices = question.get("choices")
    answer = question.get("answer")
    errors.extend(validate_string_list(context, "prompts", prompts))
    errors.extend(validate_string_list(context, "choices", choices))
    if not isinstance(answer, list):
        errors.append(f"{context}: answer must be a list aligned to prompts.")
        return errors
    if isinstance(prompts, list) and len(answer) != len(prompts):
        errors.append(f"{context}: answer length must match prompts length.")
    if isinstance(choices, list):
        valid_choices = set(choices)
        for index, value in enumerate(answer):
            if not non_empty_string(value):
                errors.append(f"{context}: answer[{index}] must be a non-empty choice string.")
            elif value not in valid_choices:
                errors.append(f"{context}: answer[{index}]={value!r} is not present in choices.")
    return errors


def validate_terminal_sim(context, question):
    errors = []
    required_commands = question.get("required_commands")
    terminal_commands = question.get("terminal_commands")
    terminal_actions = question.get("terminal_actions")

    if not isinstance(required_commands, list) or not required_commands:
        errors.append(f"{context}: required_commands must be a non-empty list.")
    else:
        for index, command in enumerate(required_commands):
            if non_empty_string(command):
                continue
            if isinstance(command, dict):
                has_match_rule = any(
                    key in command
                    for key in ("match", "matches", "prefix", "prefixes", "contains", "contains_any", "regex", "regexes")
                )
                if has_match_rule:
                    continue
            errors.append(
                f"{context}: required_commands[{index}] must be a non-empty string or a terminal rule dict."
            )

    has_terminal_commands = isinstance(terminal_commands, dict) and bool(terminal_commands)
    has_terminal_actions = isinstance(terminal_actions, list) and bool(terminal_actions)
    if terminal_commands is not None and not isinstance(terminal_commands, dict):
        errors.append(f"{context}: terminal_commands must be a dict when provided.")
    if terminal_actions is not None and not isinstance(terminal_actions, list):
        errors.append(f"{context}: terminal_actions must be a list when provided.")
    if not has_terminal_commands and not has_terminal_actions:
        errors.append(f"{context}: terminal_sim items must define terminal_commands or terminal_actions.")

    terminal_initial_state = question.get("terminal_initial_state")
    if terminal_initial_state is not None and not isinstance(terminal_initial_state, dict):
        errors.append(f"{context}: terminal_initial_state must be a dict when provided.")
    required_terminal_state = question.get("required_terminal_state")
    if required_terminal_state is not None and not isinstance(required_terminal_state, dict):
        errors.append(f"{context}: required_terminal_state must be a dict when provided.")

    options = question.get("options")
    answer = question.get("answer")
    if options:
        errors.extend(validate_option_block(context, question))
    elif answer is not None:
        errors.append(f"{context}: answer must be omitted or null when no final-choice options are defined.")

    return errors


def validate_question(question, index):
    if not isinstance(question, dict):
        return [f"Question {index + 1}: entry must be a dictionary."]

    context = question_context(question, index)
    errors = []
    for field_name in ("question", "core", "domain", "objective", "objective_id", "objective_title"):
        if not non_empty_string(question.get(field_name)):
            errors.append(f"{context}: {field_name} must be a non-empty string.")

    question_type = question.get("question_type", "multiple_choice")
    if not non_empty_string(question_type):
        question_type = "multiple_choice"
    else:
        question_type = question_type.strip().lower()
    if question_type not in QUESTION_TYPES:
        errors.append(f"{context}: unsupported question_type {question_type!r}.")
        return errors

    if question_type in {"multiple_choice", "pbq_style"}:
        errors.extend(validate_option_block(context, question))
    elif question_type == "multiple_response":
        errors.extend(validate_multiple_response(context, question))
    elif question_type == "pbq_match":
        errors.extend(validate_pbq_match(context, question))
    elif question_type == "terminal_sim":
        errors.extend(validate_terminal_sim(context, question))

    return errors


def validate_question_bank(question_bank):
    if not isinstance(question_bank, list):
        return ["Question bank must be a list."]

    errors = []
    for index, question in enumerate(question_bank):
        errors.extend(validate_question(question, index))
    return errors


def assert_valid_question_bank(question_bank):
    errors = validate_question_bank(question_bank)
    if errors:
        raise QuestionBankValidationError(errors)
