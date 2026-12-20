"""Exercise the CLI against disposable repositories. No network or third-party packages."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

CLI = Path(__file__).resolve().parents[1] / "scripts" / "review.py"


class ReviewTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="linus-review-")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve() / "项目 demo"
        self.root.mkdir()
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")

    def invoke(self, *command, expected=0, env=None):
        result = subprocess.run(
            command,
            cwd=self.root,
            env=env or self.env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
        return result

    def git(self, *args, expected=0):
        return self.invoke("git", *args, expected=expected).stdout.strip()

    def init(self):
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "Local Test")
        self.git("config", "user.email", "test@example.invalid")
        self.git("config", "core.autocrlf", "false")

    def put(self, name, data):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data.encode() if isinstance(data, str) else data)

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-qm", "fixture")
        return self.git("rev-parse", "HEAD")

    def cli(self, *args, **kwargs):
        return self.invoke(sys.executable, "-B", str(CLI), *args, **kwargs)

    def report(self, *args, **kwargs):
        return json.loads(self.cli("--format", "json", *args, **kwargs).stdout)

    def test_portable_skill_uses_its_own_scripts_and_the_target_project_rules(self):
        # Install only the shared bundle, outside the project and without client metadata.
        source = CLI.parents[1]
        skill = self.root.parent / "技能 目录" / "linus-skill"
        skill.mkdir(parents=True)
        shutil.copyfile(source / "SKILL.md", skill / "SKILL.md")
        for folder in ("config", "scripts", "references"):
            shutil.copytree(source / folder, skill / folder)
        self.put("scripts/review.py", "raise RuntimeError('project script ran')")
        self.put("changes.py", "raise RuntimeError('project module imported')")
        self.put("src/order.proto", "message Order {}\n")
        rule = {"paths": ["src/*"], "check": "verify order id"}
        self.put(".linus-review.json", json.dumps({"rules": {"orders": rule}}))

        result = self.invoke(
            sys.executable,
            "-B",
            str(skill / "scripts/review.py"),
            "--root",
            ".",
            "--files",
            "src/order.proto",
            "--format",
            "json",
        )
        report = json.loads(result.stdout)
        self.assertEqual(Path(report["root"]), self.root)
        self.assertEqual(set(report["checks"]), {"api", "orders"})
        self.assertEqual(report["checks"]["orders"], rule["check"])

    def test_unborn_index_and_untracked(self):
        self.init()
        self.assertEqual(self.report()["changes"], [])
        self.put("a 甲.proto", "message A {}\n")
        self.git("add", "a 甲.proto")
        self.put(".gitignore", "build/\n")
        self.put("build/out", "ignored")
        self.put("空.txt", "")
        self.put("last.txt", "last line")
        rows = {item["path"]: item for item in self.report()["changes"]}
        self.assertEqual(set(rows), {"a 甲.proto", ".gitignore", "空.txt", "last.txt"})
        self.assertEqual(rows["a 甲.proto"]["source"], "staged")
        self.assertEqual(rows["空.txt"]["added"], 0)
        self.assertEqual(rows["last.txt"]["added"], 1)

    def test_staged_and_unstaged_changes_do_not_cancel(self):
        self.init()
        self.put("app", "one\n")
        self.commit()
        self.put("app", "one\ntwo\n")
        self.git("add", "app")
        self.put("app", "one\n")
        before = (self.root / ".git/index").read_bytes()
        staged, unstaged = self.report()["changes"]
        self.assertEqual(staged["added"], 1)
        self.assertEqual(unstaged["removed"], 1)
        self.assertEqual(self.report("--staged")["changes"], [staged])
        self.assertEqual(self.report("--unstaged")["changes"], [unstaged])
        self.assertEqual(before, (self.root / ".git/index").read_bytes())

    def test_history_uses_merge_base_and_first_parent(self):
        self.init()
        self.put("src/a", "a")
        initial = self.commit()
        self.git("checkout", "-qb", "feature")
        self.put("feat", "feature")
        head = self.commit()
        self.git("checkout", "-q", "main")
        self.put("base", "unrelated")
        self.commit()
        self.git("checkout", "-q", "feature")
        self.put("local", "unfinished")
        self.git("add", "local")
        report = self.report("--root", "src", "--base", "main")
        self.assertEqual((report["from"], report["to"]), (initial, head))
        self.assertEqual([e["path"] for e in report["changes"]], ["feat"])
        first = self.report("--commit", initial)
        self.assertIsNone(first["from"])
        self.assertEqual(first["changes"][0]["path"], "src/a")
        self.git("restore", "--staged", "local")
        self.git("merge", "-q", "--no-edit", "main")
        merge = self.report("--commit", "HEAD")
        self.assertEqual(merge["from"], head)
        self.assertEqual([e["path"] for e in merge["changes"]], ["base"])

    def test_renames_deletions_and_binary(self):
        self.init()
        self.put("api/名称 v1", "payload")
        self.put("gone", "obsolete")
        self.commit()
        (self.root / "migrations").mkdir()
        self.git("mv", "api/名称 v1", "migrations/名称 v2")
        self.git("rm", "gone")
        self.put("img.dat", b"\x00\x01")
        self.git("add", "img.dat")
        rows = {e["path"]: e for e in self.report("--staged")["changes"]}
        moved = rows["migrations/名称 v2"]
        self.assertEqual((moved["status"], moved["old_path"]), ("R", "api/名称 v1"))
        self.assertEqual(set(moved["rules"]), {"api", "data"})
        self.assertEqual(rows["gone"]["removed"], 1)
        self.assertTrue(rows["img.dat"]["binary"])
        self.assertNotIn("added", rows["img.dat"])

    def test_unresolved_merge_emits_one_conflict(self):
        self.init()
        self.put("f", "base\n")
        self.commit()
        self.git("checkout", "-qb", "feature")
        self.put("f", "left\n")
        self.commit()
        self.git("checkout", "-q", "main")
        self.put("f", "right\n")
        self.commit()
        self.git("merge", "--no-edit", "feature", expected=1)
        (conflict,) = self.report()["changes"]
        self.assertEqual((conflict["path"], conflict["status"]), ("f", "U"))
        self.assertNotIn("added", conflict)

    def test_explicit_files_without_git(self):
        self.put("src/接口.proto", "a\nb")
        self.put("big", b"a" * (2 * 1024 * 1024 + 1))
        env = {**self.env, "PATH": ""}
        doc = self.report("--files", "src/接口.proto", "big", "big", env=env)
        small, big = doc["changes"]
        self.assertEqual(small["lines"], 2)
        self.assertNotIn("added", small)
        self.assertEqual(big["unmeasured"], "size")
        self.assertIn("api", doc["checks"])
        self.cli("--files", "src", expected=1)
        (self.root.parent / "outside").touch()
        self.cli("--files", "../outside", expected=1)

    def test_custom_rules_and_truncation(self):
        self.init()
        self.put("apps/web/api/a.sql", "a\nb\n")
        self.put("other", "x\n")
        config = {
            "rules": {
                "api": {"paths": [], "check": "disabled"},
                "local": {"paths": ["apps/*"], "check": "check old input"},
            },
            "max_files": 1,
            "large_change_lines": 2,
        }
        self.put(".linus-review.json", json.dumps(config))
        report = self.report()
        self.assertEqual(len(report["changes"]), 3)
        entry = report["changes"][0]
        self.assertEqual(entry["path"], "apps/web/api/a.sql")
        self.assertTrue(entry["large"])
        self.assertEqual(set(entry["rules"]), {"local", "data"})
        self.assertEqual(report["checks"]["local"], "check old input")
        default = self.report("--no-config")
        self.assertIn("api", default["checks"])
        self.assertNotIn("local", default["checks"])
        text = self.cli().stdout
        self.assertIn("apps/web/api/a.sql", text)
        self.assertNotIn("other", text)
        self.assertIn("--format json", text)

    def test_config_is_data_and_invalid_values_fail(self):
        self.put("f", "file")
        self.put(
            "rules.json",
            json.dumps(
                {
                    "rules": {"one": {"paths": ["f"], "check": "echo 1 > unexpected"}},
                }
            ),
        )
        result = self.report("--files", "f", "--config", "rules.json")
        self.assertEqual(result["checks"]["one"], "echo 1 > unexpected")
        self.assertFalse((self.root / "unexpected").exists())
        for data in ({"max_files": True}, {"rules": []}, {"unknown": 1}, {"rules": {"x": {}}}):
            with self.subTest(data=data):
                self.put(".linus-review.json", json.dumps(data))
                error = self.cli("--files", "f", expected=1)
                self.assertNotIn("Traceback", error.stderr)
                self.assertFalse(error.stdout)

    def test_bad_range_does_not_fall_back_to_worktree(self):
        self.init()
        self.put("f", "a")
        self.commit()
        self.put("f", "changed")
        for args in (("--base", "missing"), ("--commit", "--help")):
            error = self.cli(*args, expected=1 if args[0] == "--base" else 2)
            self.assertFalse(error.stdout)
        self.cli("--commit=--help", expected=1)
        self.cli("--staged", "--unstaged", expected=2)


if __name__ == "__main__":
    unittest.main()
