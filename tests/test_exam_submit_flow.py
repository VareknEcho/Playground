import tkinter as tk
import unittest

import app as app_module


def collect_texts(widget):
    found = []

    def walk(current):
        try:
            if "text" in current.keys():
                text = current.cget("text")
                if text:
                    found.append(text)
        except Exception:
            pass
        for child in current.winfo_children():
            walk(child)

    walk(widget)
    return found


def find_button_by_text(widget, label):
    match = {"widget": None}

    def walk(current):
        try:
            if "text" in current.keys() and current.cget("text") == label:
                match["widget"] = current
                return
        except Exception:
            pass
        for child in current.winfo_children():
            if match["widget"] is not None:
                return
            walk(child)

    walk(widget)
    return match["widget"]


class ExamSubmitFlowTests(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.root.withdraw()
        self.app = app_module.QuizApp(self.root)

    def tearDown(self):
        try:
            self.root.destroy()
        except Exception:
            pass

    def start_drill(self):
        self.app.start_exam(app_module.TRACKS["Core 2"], app_module.MODE_TEMPLATES[0])
        self.root.update_idletasks()

    def submit_through_review_dialog(self):
        self.app.show_review_screen()
        self.root.update_idletasks()
        review_windows = [child for child in self.root.winfo_children() if isinstance(child, tk.Toplevel)]
        self.assertTrue(review_windows, "Expected review dialog to open")
        review_window = review_windows[-1]
        submit_button = find_button_by_text(review_window, "Submit Exam")
        self.assertIsNotNone(submit_button, "Expected Submit Exam button in review dialog")
        submit_button.invoke()
        self.root.update_idletasks()

    def test_submit_exam_from_review_dialog_shows_results(self):
        self.start_drill()

        self.submit_through_review_dialog()

        self.assertTrue(self.app.session_submitted)
        self.assertIn("Session Results", collect_texts(self.app.container))

    def test_submit_exam_after_progress_round_trip_still_shows_results(self):
        self.start_drill()
        self.app.open_progress_from_exam()
        self.root.update_idletasks()
        self.app.return_to_exam_screen()
        self.root.update_idletasks()

        self.submit_through_review_dialog()

        self.assertTrue(self.app.session_submitted)
        self.assertIn("Session Results", collect_texts(self.app.container))


if __name__ == "__main__":
    unittest.main()
