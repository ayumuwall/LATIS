"""同じ実演フォルダーの初期化・退避・失敗時復旧を確認する。"""

import fcntl
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts.reset_game_demo import cli, reset
from tools.graph_demo.projection import read_snapshot


class ResetGameDemoTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.parent = self.root / ".latis/game-demo"
        self.work = self.parent / "live-004"
        self.work.mkdir(parents=True)
        self.db = self.work / "demo.sqlite"
        cli(self.db, "init", {"project_name": "星あつめ"})
        cli(self.db, "save-draft", dict(change_set=dict(operations=[dict(op="create_node", ref="idea",
            kind="proposal", title="ランキングの案", body="いつか作る", lifecycle="draft")]),
            record=dict(actor="test:reset", reason="退避元の履歴"), idempotency_key="reset-test"))
        for name in ("AGENTS.md", "CLAUDE.md"):
            (self.work / name).write_text("LATIS:\n追加：未採番 内容\n")
        (self.work / "index.html").write_text("前のゲーム")
        (self.work / "assets").mkdir()
        (self.work / "assets/keep.txt").write_text("保持")
        self.current = self.parent / "current.json"
        self.connection = dict(work_directory=str(self.work), database=str(self.db),
            viewer_url="http://127.0.0.1:8765", meta=cli(self.db, "meta", {}))
        self.current.write_text(json.dumps(self.connection))

    def test_keeps_directory_and_instructions_archives_history_and_repeats(self):
        inode = self.work.stat().st_ino
        before = read_snapshot(self.db)
        for _ in range(2):
            result = reset(self.root)
            self.assertEqual(self.work.stat().st_ino, inode)
            self.assertEqual(json.loads(self.current.read_text())["work_directory"], str(self.work))
            self.assertEqual(read_snapshot(self.db)["nodes"], [])
            self.assertEqual(result["meta"]["graph_revision"], 0)
            self.assertFalse((self.work / "index.html").exists())
            self.assertIn("LATIS:", (self.work / "CLAUDE.md").read_text())
        archive = self.parent / "archive/reset-0001"
        self.assertEqual(read_snapshot(archive / "demo.sqlite"), before)
        self.assertEqual((archive / "assets/keep.txt").read_text(), "保持")
        self.assertEqual((archive / "index.html").read_text(), "前のゲーム")
        self.assertFalse((self.parent / "live-005").exists())

    def test_publication_failure_restores_database_game_and_connection(self):
        before = {str(p.relative_to(self.work)): p.read_bytes() for p in self.work.rglob("*") if p.is_file()}
        current = self.current.read_bytes()
        rename = Path.rename

        def fail_new_database(source, target):
            if source.parent.name.startswith(".reset-") and source.name == "demo.sqlite":
                raise OSError("公開失敗の検査")
            return rename(source, target)

        with patch.object(Path, "rename", fail_new_database):
            with self.assertRaisesRegex(OSError, "公開失敗"):
                reset(self.root)
        self.assertEqual(self.current.read_bytes(), current)
        self.assertEqual({str(p.relative_to(self.work)): p.read_bytes() for p in self.work.rglob("*") if p.is_file()}, before)

    def test_rejects_concurrent_reset(self):
        with (self.parent / ".reset.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with self.assertRaisesRegex(RuntimeError, "実行中"):
                reset(self.root)

    def test_rejects_outside_directory_and_symlink(self):
        self.current.write_text(json.dumps(dict(self.connection, work_directory=str(self.root))))
        with self.assertRaisesRegex(ValueError, "専用フォルダー"):
            reset(self.root)
        link = self.parent / "linked"
        link.symlink_to(self.work, target_is_directory=True)
        self.current.write_text(json.dumps(dict(self.connection, work_directory=str(link), database=str(link / "demo.sqlite"))))
        with self.assertRaisesRegex(ValueError, "専用フォルダー"):
            reset(self.root)


if __name__ == "__main__":
    unittest.main()
