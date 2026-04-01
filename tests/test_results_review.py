import unittest

from ui_results import ResultsUI


class ResultsReviewTests(unittest.TestCase):
    def setUp(self):
        self.ui = ResultsUI(practice_passing_percent=75, session_trend_window=5)

    def test_review_wrong_answer_feedback_returns_selected_option_rationale(self):
        question = {
            "question_type": "multiple_choice",
            "options": ["Correct", "Tempting wrong", "Noise"],
            "answer": 0,
            "option_rationales": [
                "Correct because it addresses the root cause.",
                "This sounds plausible, but it skips the direct symptom in the prompt.",
                "This is unrelated.",
            ],
        }

        feedback = self.ui.review_wrong_answer_feedback(question, 1)

        self.assertEqual(
            feedback,
            "This sounds plausible, but it skips the direct symptom in the prompt.",
        )

    def test_review_wrong_answer_feedback_returns_none_for_correct_choice(self):
        question = {
            "question_type": "multiple_choice",
            "options": ["Correct", "Wrong"],
            "answer": 0,
            "option_rationales": ["Correct rationale", "Wrong rationale"],
        }

        feedback = self.ui.review_wrong_answer_feedback(question, 0)

        self.assertIsNone(feedback)

    def test_review_key_clue_returns_clean_text(self):
        clue = self.ui.review_key_clue({"key_clue": "  The timing of the failure is the clue.  "})

        self.assertEqual(clue, "The timing of the failure is the clue.")

    def test_review_wrong_answer_feedback_handles_multiple_response_misses_and_extras(self):
        question = {
            "question_type": "multiple_response",
            "options": ["Contain", "Reset creds", "Run trusted scan", "Ignore it"],
            "answer": [0, 1, 2],
            "option_rationales": [
                "Containment stops further spread.",
                "Credential reset protects the account.",
                "Trusted remediation removes persistence.",
                "Ignoring it leaves the compromise active.",
            ],
        }

        feedback = self.ui.review_wrong_answer_feedback(question, [0, 3])

        self.assertIn('Selected "Ignore it": Ignoring it leaves the compromise active.', feedback)
        self.assertIn('Missed "Reset creds": Credential reset protects the account.', feedback)
        self.assertIn('Missed "Run trusted scan": Trusted remediation removes persistence.', feedback)


if __name__ == "__main__":
    unittest.main()
