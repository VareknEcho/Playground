import random


class SelectionEngine:
    def __init__(
        self,
        progress_store,
        difficulty_base_weights,
        weakness_blueprint_bias,
        default_weakness_question_bias,
        max_domain_weight_boost,
        mode_weakness_blueprint_bias,
        mode_difficulty_weights,
        mode_style_weights,
        mode_weakness_question_bias,
        mode_mastery_blend,
        mastery_difficulty_weights,
        mock_recent_history_window,
        mock_recent_question_penalty,
        selection_history_limit=24,
    ):
        self.progress_store = progress_store
        self.difficulty_base_weights = difficulty_base_weights
        self.weakness_blueprint_bias = weakness_blueprint_bias
        self.default_weakness_question_bias = default_weakness_question_bias
        self.max_domain_weight_boost = max_domain_weight_boost
        self.mode_weakness_blueprint_bias = mode_weakness_blueprint_bias
        self.mode_difficulty_weights = mode_difficulty_weights
        self.mode_style_weights = mode_style_weights
        self.mode_weakness_question_bias = mode_weakness_question_bias
        self.mode_mastery_blend = mode_mastery_blend
        self.mastery_difficulty_weights = mastery_difficulty_weights
        self.mock_recent_history_window = mock_recent_history_window
        self.mock_recent_question_penalty = mock_recent_question_penalty
        self.selection_history_limit = selection_history_limit

    def bank_count_for_core(self, questions_by_core_domain, core):
        return sum(len(items) for items in questions_by_core_domain.get(core, {}).values())

    def get_objective_weakness_scores(self, question_bank, user_progress, track):
        progress = self.progress_store.normalize_user_progress(user_progress)
        objective_progress = progress.get("objectives", {}) or {}
        objective_scores = {}
        seen_objectives = set()

        for question in question_bank:
            if question.get("core") != track["core"]:
                continue
            objective = question.get("objective")
            if not objective or objective in seen_objectives:
                continue
            seen_objectives.add(objective)

            entry = objective_progress.get(objective)
            if not isinstance(entry, dict):
                continue

            attempted = self.progress_store.safe_progress_int(entry.get("attempted", 0))
            incorrect = self.progress_store.safe_progress_int(entry.get("incorrect", 0))
            if attempted <= 0:
                continue

            weakness = incorrect / max(attempted, 1)
            confidence = min(attempted / 5.0, 1.0)
            objective_scores[objective] = weakness * confidence

        return objective_scores

    def get_objective_accuracy_scores(self, question_bank, user_progress, track):
        progress = self.progress_store.normalize_user_progress(user_progress)
        objective_progress = progress.get("objectives", {}) or {}
        objective_scores = {}
        seen_objectives = set()

        for question in question_bank:
            if question.get("core") != track["core"]:
                continue
            objective = question.get("objective")
            if not objective or objective in seen_objectives:
                continue
            seen_objectives.add(objective)

            entry = objective_progress.get(objective)
            if not isinstance(entry, dict):
                continue

            attempted = self.progress_store.safe_progress_int(entry.get("attempted", 0))
            correct = self.progress_store.safe_progress_int(entry.get("correct", 0))
            if attempted <= 0:
                continue

            objective_scores[objective] = min(max(correct / attempted, 0.0), 1.0)

        return objective_scores

    def get_domain_weakness_scores(self, question_bank, user_progress, track):
        objective_scores = self.get_objective_weakness_scores(question_bank, user_progress, track)
        progress = self.progress_store.normalize_user_progress(user_progress)
        objective_progress = progress.get("objectives", {}) or {}
        domain_scores = {domain: [] for domain in track["weights"]}
        seen_pairs = set()

        for question in question_bank:
            if question.get("core") != track["core"]:
                continue

            domain = question.get("domain")
            objective = question.get("objective")
            if domain not in domain_scores or not objective:
                continue

            pair = (domain, objective)
            if pair in seen_pairs:
                continue
            seen_pairs.add(pair)

            score = objective_scores.get(objective)
            if score is None:
                continue
            entry = objective_progress.get(objective)
            if not isinstance(entry, dict):
                continue
            attempted = self.progress_store.safe_progress_int(entry.get("attempted", 0))
            if attempted <= 0:
                continue
            domain_scores[domain].append((score, attempted))

        final_scores = {}
        for domain, scores in domain_scores.items():
            if not scores:
                final_scores[domain] = 0.0
                continue
            weighted_sum = 0.0
            total_weight = 0
            for score, attempted in scores:
                weighted_sum += score * attempted
                total_weight += attempted
            final_scores[domain] = weighted_sum / max(total_weight, 1)
        return final_scores

    def blueprint_mode_bias(self, current_mode):
        mode_key = (current_mode or {}).get("key", "study")
        return self.mode_weakness_blueprint_bias.get(mode_key, self.weakness_blueprint_bias)

    def get_adjusted_domain_weights(
        self,
        question_bank,
        user_progress,
        track,
        current_mode,
        bias_strength=None,
        max_boost=None,
    ):
        if max_boost is None:
            max_boost = self.max_domain_weight_boost
        weakness_scores = self.get_domain_weakness_scores(question_bank, user_progress, track)
        if bias_strength is None:
            bias_strength = self.blueprint_mode_bias(current_mode)
        adjusted = {}

        for domain, base_weight in track["weights"].items():
            weakness_score = weakness_scores.get(domain, 0.0)
            boost = min(1.0 + (bias_strength * weakness_score), max_boost)
            adjusted[domain] = base_weight * boost

        return adjusted

    def normalize_question_difficulty(self, value):
        if isinstance(value, str):
            normalized = value.strip().lower()
            if normalized in self.difficulty_base_weights:
                return normalized
        return "medium"

    def normalize_question_style(self, value):
        if isinstance(value, str):
            normalized = value.strip().lower()
            if normalized in {"recall", "scenario"}:
                return normalized
        return "scenario"

    def objective_mastery_band(self, objective_accuracy):
        if objective_accuracy is None:
            return "unknown"
        if objective_accuracy < 0.6:
            return "weak"
        if objective_accuracy < 0.8:
            return "developing"
        return "strong"

    def question_difficulty_weight(self, question, objective_accuracy_scores, current_mode):
        difficulty = self.normalize_question_difficulty(question.get("difficulty"))
        mode_key = (current_mode or {}).get("key", "study")
        mode_profile = self.mode_difficulty_weights.get(mode_key, self.mode_difficulty_weights["study"])
        objective_accuracy = objective_accuracy_scores.get(question.get("objective"))
        mastery_profile = self.mastery_difficulty_weights[self.objective_mastery_band(objective_accuracy)]
        mastery_blend = self.mode_mastery_blend.get(mode_key, 1.0)
        mastery_factor = 1.0 + ((mastery_profile.get(difficulty, 1.0) - 1.0) * mastery_blend)
        return self.difficulty_base_weights[difficulty] * mode_profile.get(difficulty, 1.0) * mastery_factor

    def question_style_weight(self, question, current_mode):
        style = self.normalize_question_style(question.get("style"))
        mode_key = (current_mode or {}).get("key", "study")
        mode_profile = self.mode_style_weights.get(mode_key, self.mode_style_weights["study"])
        return mode_profile.get(style, 1.0)

    def weakness_question_bias(self, current_mode):
        mode_key = (current_mode or {}).get("key", "study")
        return self.mode_weakness_question_bias.get(mode_key, self.default_weakness_question_bias)

    def recent_history_for_mode(self, selection_history, current_track, current_mode, window=None):
        if current_track is None or current_mode is None:
            return []
        core = current_track.get("core")
        mode_key = current_mode.get("key")
        history = [
            entry
            for entry in (selection_history or [])
            if entry.get("core") == core and entry.get("mode_key") == mode_key
        ]
        if window is None:
            window = self.mock_recent_history_window
        return history[-window:]

    def recent_question_penalty(self, question, selection_history, current_track, current_mode):
        mode_key = (current_mode or {}).get("key", "study")
        if mode_key != "mock":
            return 1.0
        prompt = question["question"]
        matches = sum(
            1
            for entry in self.recent_history_for_mode(
                selection_history,
                current_track,
                current_mode,
                self.mock_recent_history_window,
            )
            if prompt in entry.get("questions", set())
        )
        if matches <= 0:
            return 1.0
        return self.mock_recent_question_penalty ** matches

    def weighted_question_order(
        self,
        questions_for_domain,
        objective_scores,
        objective_accuracy_scores,
        current_track,
        current_mode,
        selection_history,
    ):
        weighted = []
        for question in questions_for_domain:
            objective_score = objective_scores.get(question.get("objective"), 0.0)
            difficulty_weight = self.question_difficulty_weight(question, objective_accuracy_scores, current_mode)
            style_weight = self.question_style_weight(question, current_mode)
            recency_penalty = self.recent_question_penalty(question, selection_history, current_track, current_mode)
            weight = (
                (1.0 + (self.weakness_question_bias(current_mode) * objective_score))
                * difficulty_weight
                * style_weight
                * recency_penalty
            )
            key = random.random() ** (1.0 / max(weight, 0.001))
            weighted.append((key, question))
        weighted.sort(key=lambda item: item[0], reverse=True)
        return [question for _key, question in weighted]

    def resolve_session_mode(self, questions_by_core_domain, track, mode):
        available_count = self.bank_count_for_core(questions_by_core_domain, track["core"])
        return available_count, {
            **mode,
            "count": min(mode["count"], available_count),
        }

    def build_domain_blueprint(
        self,
        track,
        count,
        question_bank,
        questions_by_core_domain,
        user_progress,
        current_mode,
    ):
        pools = questions_by_core_domain.get(track["core"], {})
        domain_weakness_scores = self.get_domain_weakness_scores(question_bank, user_progress, track)
        adjusted_weights = {
            domain: weight
            for domain, weight in self.get_adjusted_domain_weights(
                question_bank,
                user_progress,
                track,
                current_mode,
            ).items()
            if pools.get(domain)
        }
        total_adjusted_weight = sum(adjusted_weights.values())
        if total_adjusted_weight <= 0:
            adjusted_weights = {
                domain: track["weights"][domain]
                for domain in track["weights"]
                if pools.get(domain)
            }
            total_adjusted_weight = sum(adjusted_weights.values())

        exact_targets = {
            domain: count * (adjusted_weights[domain] / total_adjusted_weight)
            for domain in adjusted_weights
        }
        allocated = {
            domain: min(int(exact_target), len(pools[domain]))
            for domain, exact_target in exact_targets.items()
        }

        assigned = sum(allocated.values())
        while assigned < count:
            candidates = [
                domain
                for domain in exact_targets
                if allocated.get(domain, 0) < len(pools.get(domain, []))
            ]
            if not candidates:
                break
            domain = max(
                candidates,
                key=lambda item: (
                    exact_targets[item] - allocated.get(item, 0),
                    domain_weakness_scores.get(item, 0.0),
                    track["weights"][item],
                    len(pools[item]) - allocated.get(item, 0),
                ),
            )
            allocated[domain] = allocated.get(domain, 0) + 1
            assigned += 1

        return allocated

    def build_session_questions(
        self,
        core,
        blueprint,
        question_bank,
        questions_by_core_domain,
        user_progress,
        current_track,
        current_mode,
        selection_history,
    ):
        objective_scores = {}
        objective_accuracy_scores = {}
        if current_track is not None and current_track.get("core") == core:
            objective_scores = self.get_objective_weakness_scores(question_bank, user_progress, current_track)
            objective_accuracy_scores = self.get_objective_accuracy_scores(question_bank, user_progress, current_track)
        pools = {
            domain: self.weighted_question_order(
                items,
                objective_scores,
                objective_accuracy_scores,
                current_track,
                current_mode,
                selection_history,
            )
            for domain, items in questions_by_core_domain.get(core, {}).items()
        }
        selected = []
        for domain, count in blueprint.items():
            selected.extend(pools[domain][:count])
        random.shuffle(selected)
        return selected

    def prepare_session_selection(
        self,
        track,
        mode,
        question_bank,
        questions_by_core_domain,
        user_progress,
        selection_history,
    ):
        available_count, resolved_mode = self.resolve_session_mode(questions_by_core_domain, track, mode)
        question_count = resolved_mode["count"]
        if question_count == 0:
            return available_count, resolved_mode, {}, [], list(selection_history or [])

        blueprint = self.build_domain_blueprint(
            track,
            question_count,
            question_bank,
            questions_by_core_domain,
            user_progress,
            resolved_mode,
        )
        session_questions = self.build_session_questions(
            track["core"],
            blueprint,
            question_bank,
            questions_by_core_domain,
            user_progress,
            track,
            resolved_mode,
            selection_history,
        )

        updated_selection_history = list(selection_history or [])
        updated_selection_history.append(
            {
                "core": track["core"],
                "mode_key": resolved_mode["key"],
                "questions": {question["question"] for question in session_questions},
            }
        )
        if len(updated_selection_history) > self.selection_history_limit:
            updated_selection_history = updated_selection_history[-self.selection_history_limit:]

        return available_count, resolved_mode, blueprint, session_questions, updated_selection_history
