import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


CLI = Path(__file__).resolve().parents[1] / "tools/hoi4.py"


class LookupTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.game = Path(temp.name) / "中文路径"
        docs = self.game / "documentation"
        docs.mkdir(parents=True)
        (self.game / "hoi4.exe").touch()
        (self.game / "launcher-settings.json").write_text('{"version":"test-patch"}', "utf-8")
        (docs / "effects_documentation.md").write_text(
            "## sample\n* Supported Scopes: COUNTRY\n```\n## example comment\nkeep this line\n```\n", "utf-8")
        (docs / "triggers_documentation.md").write_text("## sample\n* Supported Scopes: STATE\n", "utf-8")
        (docs / "modifiers_documentation.md").write_text(
            '## <span id="speed"></span>speed_<Building>\n* **Modified types**: arms_factory\n'
            '## <span id="speed"></span>speed_<Building>\n* **Modified types**: dockyard\n', "utf-8")
        events = self.game / "events"
        events.mkdir()
        (events / "testcase_events.txt").write_text(
            '# sample = no\ntext = "sample = no"\nlong_sample = no\nif = { sample > 5 }\n', "utf-8-sig")

    def query(self, name, expected_status=0):
        run = subprocess.run([sys.executable, str(CLI), "lookup", name, "--json"],
                             env={**os.environ, "HOI4_GAME_DIR": str(self.game)},
                             capture_output=True, encoding="utf-8")
        self.assertEqual(run.returncode, expected_status, run.stderr)
        return json.loads(run.stdout)

    def test_collision_and_active_script_reference(self):
        result = self.query("SaMpLe")
        self.assertEqual(result["game_version"], "test-patch")
        self.assertEqual([(e["kind"], e["scopes"]) for e in result["entries"]],
                         [("effect", ["COUNTRY"]), ("trigger", ["STATE"])])
        self.assertIn("keep this line", result["entries"][0]["description"])
        self.assertEqual(result["examples"], [
            {"path": "events/testcase_events.txt", "line": 4, "snippet": "sample > 5"}])

    def test_dynamic_types_and_misses(self):
        self.assertEqual(len(self.query("speed_<Building>")["entries"]), 2)
        self.assertEqual(self.query("speed_dockyard")["entries"][0]["line"], 3)
        self.assertEqual(self.query("speed_unknown", 1)["entries"], [])
        self.assertEqual(self.query("long_sample")["entries"], [])
        self.assertEqual(self.query("sampl", 1)["suggestions"], ["sample"])


if __name__ == "__main__":
    unittest.main()
