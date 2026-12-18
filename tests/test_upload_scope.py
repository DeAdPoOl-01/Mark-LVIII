"""The model cannot redirect file processing to an arbitrary local path."""

import unittest

from core.upload_scope import bind_selected_file


class UploadScopeTests(unittest.TestCase):
    def test_selected_ui_file_overrides_model_supplied_path(self):
        args = {"action": "summarize", "file_path": r"C:\Users\me\.ssh\id_rsa"}
        bound = bind_selected_file(args, r"C:\Users\me\Downloads\report.pdf")
        self.assertEqual(bound["file_path"], r"C:\Users\me\Downloads\report.pdf")
        self.assertEqual(bound["action"], "summarize")
        self.assertEqual(args["file_path"], r"C:\Users\me\.ssh\id_rsa")

    def test_missing_ui_selection_clears_model_supplied_path(self):
        bound = bind_selected_file(
            {"action": "read", "file_path": r"C:\Users\me\config\api_keys.json"},
            None,
        )
        self.assertEqual(bound["file_path"], "")
        self.assertEqual(bound["action"], "read")

    def test_empty_arguments_are_supported(self):
        self.assertEqual(bind_selected_file(None, None), {"file_path": ""})


if __name__ == "__main__":
    unittest.main()
