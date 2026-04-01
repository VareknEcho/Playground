import unittest

from terminal_sim import TerminalSimEngine


class TerminalSimRegressionTests(unittest.TestCase):
    def setUp(self):
        self.engine = TerminalSimEngine()

    def test_terminal_rule_matches_rejects_invalid_regex(self):
        self.assertFalse(self.engine.terminal_rule_matches({"regex": "("}, "dir"))

    def test_terminal_rule_matches_rejects_nested_quantifier_regex(self):
        self.assertFalse(
            self.engine.terminal_rule_matches({"regex": r"(a+)+b"}, "aaaaaaaaaaaaaaaaaaaaac")
        )

    def test_terminal_rule_matches_allows_safe_regex(self):
        self.assertTrue(
            self.engine.terminal_rule_matches(
                {"regex": r"sc config spooler start=\s*auto"},
                "sc config spooler start= auto",
            )
        )

    def test_set_terminal_state_value_rejects_excessive_path_depth(self):
        state = {}

        updated = self.engine.set_terminal_state_value(
            state,
            "terminal.user_data.x.y.z.w.v.extra.more",
            "value",
        )

        self.assertFalse(updated)
        self.assertEqual(state, {})

    def test_set_terminal_state_value_rejects_non_dict_intermediate(self):
        state = {"terminal": "busy"}

        updated = self.engine.set_terminal_state_value(state, "terminal.cwd", "C:\\")

        self.assertFalse(updated)
        self.assertEqual(state, {"terminal": "busy"})

    def test_set_terminal_state_value_allows_normal_nested_paths(self):
        state = {}

        updated = self.engine.set_terminal_state_value(state, "terminal.flags.ready", True)

        self.assertTrue(updated)
        self.assertEqual(state["terminal"]["flags"]["ready"], True)


if __name__ == "__main__":
    unittest.main()
