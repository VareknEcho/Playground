import unittest
from unittest import mock

import main
import questions
from question_validation import QuestionBankValidationError, assert_valid_question_bank, validate_question_bank


class QuestionValidationTests(unittest.TestCase):
    def valid_multiple_choice_fixture(self):
        return {
            "question": "Which control is best for securing a workstation login?",
            "core": "Core 2",
            "domain": "Security",
            "objective": "220-1202 2.1: Explain common security concepts",
            "objective_id": "220-1202 2.1",
            "objective_title": "Explain common security concepts",
            "question_type": "multiple_choice",
            "options": ["Password", "Wallpaper"],
            "answer": 0,
        }

    def test_current_question_bank_is_valid(self):
        assert_valid_question_bank(questions.questions)

    def test_validate_question_bank_rejects_missing_options_for_multiple_choice(self):
        invalid_question = self.valid_multiple_choice_fixture()
        invalid_question.pop("options")

        errors = validate_question_bank([invalid_question])

        self.assertTrue(any("options must be a non-empty list" in error for error in errors))

    def test_validate_question_bank_rejects_bad_pbq_match_answer_shape(self):
        invalid_question = {
            "question": "Match each service to the correct port.",
            "core": "Core 1",
            "domain": "Networking",
            "objective": "220-1201 2.1: Compare and contrast TCP/UDP ports, protocols, and their purposes",
            "objective_id": "220-1201 2.1",
            "objective_title": "Compare and contrast TCP/UDP ports, protocols, and their purposes",
            "question_type": "pbq_match",
            "prompts": ["HTTPS", "RDP"],
            "choices": ["443", "3389"],
            "answer": ["443"],
        }

        errors = validate_question_bank([invalid_question])

        self.assertTrue(any("answer length must match prompts length" in error for error in errors))

    def test_validate_question_bank_rejects_terminal_sim_without_terminal_logic(self):
        invalid_question = {
            "question": "Use the simulated terminal to diagnose the issue.",
            "core": "Core 2",
            "domain": "Software Troubleshooting",
            "objective": "220-1202 3.1: Troubleshoot common Windows OS issues",
            "objective_id": "220-1202 3.1",
            "objective_title": "Troubleshoot common Windows OS issues",
            "question_type": "terminal_sim",
            "required_commands": ["ipconfig /all"],
        }

        errors = validate_question_bank([invalid_question])

        self.assertTrue(any("must define terminal_commands or terminal_actions" in error for error in errors))

    def test_validate_question_bank_allows_rule_dict_required_commands(self):
        valid_question = {
            "question": "Use the simulated terminal to inspect the issue.",
            "core": "Core 2",
            "domain": "Software Troubleshooting",
            "objective": "220-1202 3.1: Troubleshoot common Windows OS issues",
            "objective_id": "220-1202 3.1",
            "objective_title": "Troubleshoot common Windows OS issues",
            "question_type": "terminal_sim",
            "required_commands": [
                {"label": "Inspect DNS", "regex": r"ipconfig /displaydns"},
                "type hosts",
            ],
            "terminal_commands": {"ipconfig /displaydns": "cached records"},
        }

        assert_valid_question_bank([valid_question])

    def test_create_headless_fails_fast_on_invalid_question_bank(self):
        invalid_bank = [
            {
                "question": "Broken question",
                "core": "Core 2",
                "domain": "Security",
                "objective": "220-1202 2.1: Explain common security concepts",
                "objective_id": "220-1202 2.1",
                "objective_title": "Explain common security concepts",
                "question_type": "multiple_choice",
                "answer": 0,
            }
        ]

        with mock.patch("app.questions.questions", invalid_bank):
            with self.assertRaises(QuestionBankValidationError):
                main.QuizApp.create_headless()


if __name__ == "__main__":
    unittest.main()
