import unittest
from unittest.mock import patch

from sandbox.local_agents import run_agent_pipeline


class LocalAgentPipelineTests(unittest.TestCase):
    @patch("sandbox.local_agents._ask_agent")
    def test_pilot_runs_planner_specialist_and_reviewer(self, ask_agent):
        ask_agent.side_effect = ["plan output", "specialist output", "reviewed final"]
        result = run_agent_pipeline("Create a defensive checklist", "qwen3.5:4b", True)

        self.assertTrue(result["ok"])
        self.assertEqual(result["mode"], "PILOT")
        self.assertEqual([item["agent"] for item in result["agents"]],
                         ["PLANNER", "SPECIALIST", "REVIEWER"])
        self.assertEqual(result["response"], "reviewed final")
        self.assertEqual(ask_agent.call_count, 3)

    def test_rejects_empty_prompt(self):
        with self.assertRaises(ValueError):
            run_agent_pipeline("  ", "qwen3.5:4b")

    def test_rejects_missing_model(self):
        with self.assertRaises(ValueError):
            run_agent_pipeline("Do some work", "")


if __name__ == "__main__":
    unittest.main()
