#!/usr/bin/env python3
"""実演フォルダーを維持し、ゲームとLATISを空に戻す。旧実演は退避する。"""

import argparse
import fcntl
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.graph_demo.labels import write_index

KEEP = {"AGENTS.md", "CLAUDE.md"}


def write_json(path, value):
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    try:
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def cli(database, operation, request):
    result = subprocess.run([sys.executable, str(ROOT / "bin/latis"), "--db", str(database), operation],
        input=json.dumps(request, ensure_ascii=False), text=True, capture_output=True, timeout=15)
    response = json.loads(result.stdout)
    if result.returncode or not response["ok"]:
        raise RuntimeError(f"LATISの{operation}に失敗しました: {response}")
    return response["data"]


def reset(root=ROOT):
    started = time.monotonic()
    parent = Path(root).resolve() / ".latis/game-demo"
    current = parent / "current.json"
    if (parent.is_symlink() or not parent.resolve().is_relative_to(Path(root).resolve())
            or not current.is_file() or current.is_symlink()):
        raise ValueError("ゲームデモの接続情報がありません。通常のDBは初期化しません。")
    with (parent / ".reset.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError("別のリセットが実行中です。") from None
        previous_bytes = current.read_bytes()
        previous = json.loads(previous_bytes)
        work = Path(previous["work_directory"])
        database = Path(previous["database"])
        if (not work.is_absolute() or work.is_symlink() or not work.is_dir()
                or work.resolve().parent != parent.resolve() or work.name.startswith(".")
                or work.name == "archive" or database != work / "demo.sqlite" or database.is_symlink()):
            raise ValueError("展示専用フォルダー以外はリセットできません。")
        for name in KEEP:
            if not (work / name).is_file() or (work / name).is_symlink():
                raise ValueError(f"開始指示がありません: {name}")
        old_meta = cli(database, "meta", {})
        archives = parent / "archive"
        if archives.is_symlink():
            raise ValueError("退避先にシンボリックリンクは使えません。")
        archives.mkdir(exist_ok=True)
        number = 1
        while (archives / f"reset-{number:04d}").exists():
            number += 1
        archive = archives / f"reset-{number:04d}"
        with tempfile.TemporaryDirectory(prefix=".reset-", dir=parent) as directory:
            staging = Path(directory)
            cli(staging / "demo.sqlite", "init", {"project_name": old_meta["project_name"]})
            meta = cli(staging / "demo.sqlite", "meta", {})
            write_index(staging / "demo.sqlite", staging / "latis-display-numbers.json")
            connection = dict(previous, previous_database=str(archive / "demo.sqlite"), meta=meta)
            write_json(staging / "connection.json", connection)
            record = dict(work_directory=str(work), archive=str(archive), previous_meta=old_meta,
                meta=meta, observed_at=datetime.now(timezone.utc).isoformat(), viewer_url=previous["viewer_url"],
                server_restarted=False)
            write_json(staging / "reset.json", record)
            if current.read_bytes() != previous_bytes:
                raise RuntimeError("接続先が変更されました。リセットを中止します。")
            archive.mkdir()
            for name in KEEP:
                shutil.copy2(work / name, archive / name)
            moved, published = [], []
            try:
                # フォルダーは動かさない。起動済みClaudeの作業ディレクトリも維持する。
                for source in sorted(work.iterdir()):
                    if source.name not in KEEP:
                        target = archive / source.name
                        source.rename(target)
                        moved.append((source, target))
                for source in staging.iterdir():
                    target = work / source.name
                    source.rename(target)
                    published.append((source, target))
                write_json(current, connection)
            except BaseException:
                for source, target in reversed(published):
                    target.rename(source)
                for source, target in reversed(moved):
                    target.rename(source)
                raise
            record["elapsed_seconds"] = round(time.monotonic() - started, 3)
            write_json(work / "reset.json", record)
            return record


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    try:
        result = reset()
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        print(f"リセットできませんでした: {error}", file=sys.stderr)
        return 1
    print(f"リセットしました（{result['elapsed_seconds']:.3f}秒）。仕様0件から始められます。")
    print(f"作業場所: {result['work_directory']}")
    print(f"前の実演: {result['archive']}")
    print(f"画面を再読み込みしてください: {result['viewer_url']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
