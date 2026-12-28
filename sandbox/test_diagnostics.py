import unittest

from sandbox.diagnostics import build_diagnostics, validate_model_id


class DiagnosticsTests(unittest.TestCase):
    def test_stopped_ollama_has_start_action(self):
        result = build_diagnostics({
            "ollama": {"installed": True, "running": False, "models": [], "error": "API offline"},
            "ai": {"ready": False, "state": "offline"},
            "gpu": {"available": True},
        })
        issue = next(item for item in result["issues"] if item["id"] == "ollama_stopped")
        self.assertEqual(issue["action"], "start-ollama")
        self.assertFalse(issue["requires_confirmation"])

    def test_empty_model_list_requires_confirmation(self):
        result = build_diagnostics({
            "ollama": {"installed": True, "running": True, "models": []},
            "ai": {"ready": False, "state": "offline"},
            "gpu": {"available": True},
        })
        issue = next(item for item in result["issues"] if item["id"] == "ollama_no_models")
        self.assertTrue(issue["requires_confirmation"])

    def test_model_validation_rejects_command_injection(self):
        with self.assertRaises(ValueError):
            validate_model_id("qwen; shutdown /s")

    def test_model_validation_accepts_normal_tag(self):
        self.assertEqual(validate_model_id("qwen3.5:4b"), "qwen3.5:4b")


if __name__ == "__main__":
    unittest.main()
