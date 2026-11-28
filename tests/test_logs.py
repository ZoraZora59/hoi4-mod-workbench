import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SLUG = "log_probe"


def entry(clock, message):
    return f"[{clock}][no_game_date][persistent.cpp:68]: {message}"


class LogsTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=ROOT)
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name) / "测试工作区"
        scripts = self.work / "tools"
        scripts.mkdir(parents=True)
        for source in (ROOT / "tools").glob("*.py"):
            shutil.copyfile(source, scripts / source.name)
        mod = self.work / "mods" / SLUG
        mod.mkdir(parents=True)
        (mod / "descriptor.mod").write_text(
            'version="0.1.0"\nname="日志测试"\nsupported_version="1.20.*"\n', "utf-8")
        self.logs = self.work / "user" / "logs"
        self.logs.mkdir(parents=True)
        self.write("error.log")
        self.write("text.log")
        game = self.work / "game"
        game.mkdir()
        (game / "hoi4.exe").touch()
        (game / "launcher-settings.json").write_text(
            json.dumps({"version": "1.20.1", "rawVersion": "1.20.1.0",
                        "gameDataPath": str(self.logs.parent)}), "utf-8")
        self.env = {**os.environ, "PYTHONUTF8": "1", "HOI4_GAME_DIR": str(game),
                    "HOI4_USER_DIR": str(self.logs.parent)}

    def write(self, name, *lines):
        (self.logs / name).write_text("".join(line + "\n" for line in lines), "utf-8")

    def logs_cli(self, operation, *options, expected=0):
        run = subprocess.run(
            [sys.executable, str(self.work / "tools/hoi4.py"), "logs", operation, SLUG, *options],
            cwd=self.work, env=self.env, capture_output=True, encoding="utf-8", timeout=15)
        self.assertEqual(run.returncode, expected, run.stdout + run.stderr)
        return run.stdout

    def diff(self, expected):
        result = json.loads(self.logs_cli("diff", "--json", expected=expected))
        self.assertIsInstance(result["warnings"], list)
        self.assertTrue(all(isinstance(warning, str) for warning in result["warnings"]))
        return result["changes"]

    def test_timestamps_and_repeat_counts(self):
        self.write("error.log", entry("09:00:00", "重复"), entry("09:00:01", "重复"))
        self.logs_cli("baseline")
        self.write("error.log", entry("11:15:00", "重复"), entry("11:15:01", "重复"))
        self.assertEqual(self.diff(0), [])
        self.write("error.log", *(entry(f"11:20:0{i}", "重复") for i in range(3)))
        change, = self.diff(1)
        self.assertEqual((change["file"], change["added_count"], change["baseline_count"],
                          change["current_count"], change["line"]), ("error.log", 1, 2, 3, 3))

    def test_same_message_in_another_log_keeps_multiline_evidence(self):
        detail = "    第二行，保留缩进"
        self.write("error.log", entry("08:00:00", "甲"), detail)
        self.write("text.log", entry("08:00:00", "乙"))
        self.logs_cli("baseline")
        self.write("error.log")
        start = entry("14:05:20", "甲")
        self.write("text.log", entry("14:05:19", "乙"), start, detail)
        change, = self.diff(1)
        self.assertEqual((change["file"], change["line"]), ("text.log", 2))
        self.assertEqual(change["raw"].splitlines(), [start, detail])
        self.assertEqual((change["added_count"], change["baseline_count"], change["current_count"]),
                         (1, 0, 1))

    def test_baseline_requires_explicit_replacement(self):
        self.logs_cli("baseline")
        self.write("error.log", entry("10:00:00", "新增"))
        self.logs_cli("baseline", expected=2)
        self.assertEqual(len(self.diff(1)), 1)
        self.logs_cli("baseline", "--replace")
        self.assertEqual(self.diff(0), [])

    def test_missing_baseline_and_missing_error_log(self):
        self.logs_cli("diff", "--json", expected=2)
        (self.logs / "error.log").unlink()
        self.logs_cli("baseline", expected=2)
        self.write("error.log", entry("10:00:00", "存在"))
        self.logs_cli("baseline")
        (self.logs / "error.log").unlink()
        self.logs_cli("diff", "--json", expected=2)

    def test_partial_diff_and_source_paths(self):
        events = self.work / "mods" / SLUG / "events"
        events.mkdir()
        (events / "中文 测试.txt").touch()
        self.logs_cli("baseline")
        (self.logs / "text.log").unlink()
        self.write("error.log", entry("08:00:00", "error in events/中文 测试.txt:6"),
                   entry("08:00:01", "error in E:/foreign/mod/events/中文 测试.txt:6"))
        report = json.loads(self.logs_cli("diff", "--json", expected=2))
        self.assertFalse(report["complete"])
        self.assertEqual([c["mod_files"] for c in report["changes"]], [["events/中文 测试.txt"], []])
        self.assertTrue(any("text.log" in w for w in report["warnings"]))

    def test_game_dates_and_changed_test_conditions(self):
        config = self.logs.parent / "dlc_load.json"
        config.write_text('{"enabled_mods":[],"disabled_dlcs":[]}', "utf-8")
        (self.logs / "code_revisions.log").write_text("game_hash_long: 1111\n", "utf-8")
        self.write("error.log", "[09:45:00][1936.01.02.03]: 缺少文件 line: 12")
        self.logs_cli("baseline")
        self.write("error.log", "[10:07:00][1937.02.03.04]: 缺少文件 line: 12",
                   "[10:07:00][1937.02.03.04]: 缺少文件 line: 13")
        config.write_text(json.dumps({"enabled_mods": [f"mod/{SLUG}.mod"], "disabled_dlcs": ["example"]}), "utf-8")
        (self.logs / "code_revisions.log").write_text("game_hash_long: 2222\n", "utf-8")
        report = json.loads(self.logs_cli("diff", "--json", expected=1))
        change, = report["changes"]
        self.assertEqual(change["line"], 2)
        self.assertIn("line: 13", change["raw"])
        self.assertTrue(any("DLC" in w for w in report["warnings"]))
        self.assertTrue(any("构建" in w for w in report["warnings"]))


if __name__ == "__main__":
    unittest.main()
