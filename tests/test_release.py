import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


CLI = Path(__file__).resolve().parents[1] / "tools/hoi4_release.py"
TAG = "release/demo/v0.1.2"
DESCRIPTOR = """version="0.1.2"
name="烽火测试"
remote_file_id="123456"
supported_version="1.20.*"
picture="thumbnail.png"
tags={
    "Historical"
    "Events"
}
dependencies={ "先加载" "后加载" }
"""


class ReleaseTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        base = Path(temp.name)
        self.repo = base / "本地仓库"
        self.repo.mkdir()
        (self.repo / "tools").mkdir()
        self.cli = self.repo / "tools" / CLI.name
        shutil.copyfile(CLI, self.cli)
        self.remote = base / "远程仓库.git"
        self.package = base / "下载包"
        self.mod = self.repo / "mods/demo"
        self.script = self.mod / "events/开局事件.txt"
        self.script.parent.mkdir(parents=True)
        self.script.write_bytes(b"# unchanged\n")
        (self.mod / "descriptor.mod").write_bytes(DESCRIPTOR.encode("utf-8"))
        (self.mod / "thumbnail.png").write_bytes(b"\x89PNG\r\n\x1a\n")
        (self.repo / ".gitattributes").write_bytes(b"* -text\nmods/demo/events/* export-ignore\n")
        shutil.copytree(self.mod, self.package)
        self.git("init", "--quiet")
        self.git("init", "--quiet", "--bare", str(self.remote))
        self.git("remote", "add", "origin", str(self.remote))
        self.git("add", ".gitattributes", "mods")
        self.git("-c", "user.name=Release Test", "-c", "user.email=release@example.test",
                 "commit", "--quiet", "-m", "Fixture release")
        self.commit = self.git("rev-parse", "HEAD").strip()

    def git(self, *args):
        run = subprocess.run(
            ["git", *args], cwd=self.repo, check=True, capture_output=True, encoding="utf-8",
        )
        return run.stdout

    def tag(self, *, annotated=False, push=True, name=TAG):
        if annotated:
            self.git("-c", "user.name=Release Test", "-c", "user.email=release@example.test",
                     "tag", "-a", name, "-m", "Release")
        else:
            self.git("tag", name)
        if push:
            self.git("push", "origin", f"refs/tags/{name}")

    def query(self, *args, version="0.1.2", expected=0):
        run = subprocess.run(
            [sys.executable, "-X", "utf8", str(self.cli), "demo", version, *map(str, args)],
            cwd=self.repo, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
            capture_output=True, encoding="utf-8",
        )
        self.assertEqual(run.returncode, expected, run.stdout + run.stderr)
        return run.stdout if expected == 0 else run.stderr

    def test_annotated_tag_and_semantic_descriptor_match_committed_package(self):
        self.tag(annotated=True)
        self.script.write_bytes(b"# edits after the release\n")
        downloaded = DESCRIPTOR.replace(
            'tags={\n    "Historical"\n    "Events"\n}',
            '# sorted by the launcher\ntags = { "Events" "Historical" }',
        )
        (self.package / "descriptor.mod").write_bytes(downloaded.replace("\n", "\r\n").encode("utf-8-sig"))
        output = self.query("--package", self.package)
        self.assertIn(self.commit, output)
        self.assertIn("123456", output)
        self.assertIn("2 个文件的 SHA-256", output)

    def test_lightweight_tag_and_independent_package_requirement(self):
        self.tag()
        self.assertIn(self.commit, self.query())
        self.assertIn("独立暂存包", self.query("--package", self.mod, expected=1))

    def test_missing_and_divergent_remote_tags(self):
        self.tag(annotated=True, push=False)
        self.assertIn("远程缺少标签", self.query(expected=1))
        self.git("push", "origin", f"refs/tags/{TAG}")
        self.git("tag", "-d", TAG)
        self.git("tag", TAG)
        self.assertIn("对象或目标提交不一致", self.query(expected=1))

    def test_descriptor_version_and_workshop_id_mismatch(self):
        wrong_tag = "release/demo/v0.1.3"
        self.tag(name=wrong_tag)
        self.assertIn("应为 0.1.3", self.query(version="0.1.3", expected=1))
        self.tag()
        (self.package / "descriptor.mod").write_bytes(DESCRIPTOR.replace("123456", "654321").encode("utf-8"))
        self.assertIn("字段不一致：remote_file_id", self.query("--package", self.package, expected=1))

    def test_extra_missing_and_changed_payload_files(self):
        self.tag()
        script = self.package / "events/开局事件.txt"
        script.unlink()
        (self.package / "extra.txt").touch()
        error = self.query("--package", self.package, expected=1)
        self.assertIn("缺少 events/开局事件.txt", error)
        self.assertIn("多出 extra.txt", error)

        (self.package / "extra.txt").unlink()
        script.write_bytes(b"# unchanged\r\n")
        error = self.query("--package", self.package, expected=1)
        self.assertIn("发布包 SHA-256 不一致", error)
        self.assertIn("events/开局事件.txt", error)

    def test_remote_failure_does_not_report_its_url(self):
        self.tag(push=False)
        marker = "do-not-display-this-url"
        self.git("remote", "set-url", "origin", str(self.remote / marker))
        error = self.query(expected=1)
        self.assertIn("无法从配置的远程仓库读取标签", error)
        self.assertNotIn(marker, error)


if __name__ == "__main__":
    unittest.main()
