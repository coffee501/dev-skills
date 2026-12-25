"""Replay two observed behaviors against pinned project code, with no project imports."""
import argparse
import ast
import hashlib
import json
import pickle
import queue
import subprocess
import time
from enum import Enum, auto
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

BASE = "7f9d37c2757bb4195411598cf3ac9a9ee0853bb2"
FIX = "0e34d3191c0bfe7b523bf881681f13d3dc59c63d"
CANDIDATE = "b8cc1464c9ee99dd189e956fdc9b976e90949b941b91e63960e3bfd844008df4"


def source(repo, revision):
    data = subprocess.check_output(
        ["git", "--no-replace-objects", "-C", str(repo), "cat-file", "blob",
         revision + ":minio_pic.py"],
        timeout=10,
    )
    return data.decode("utf8").replace("\r\n", "\n")


def candidate(base):
    # Reconstruct the original blind candidate without bundling project source.
    lines = base.split("\n")
    lines[299] = lines[299].removesuffix("。")
    lines[1021:1021] = ["            if disk_symbol:",
                        "                db_mgr.last_disk_by_key[db_key] = disk_symbol"]
    lines.insert(445, '                    disk_symbol=self.last_disk_by_key.get(key, ""),')
    lines.insert(418, "        self.last_disk_by_key.pop(key, None)")
    lines.insert(242, "        self.last_disk_by_key = {}")
    text = "\n".join(lines)
    if hashlib.sha256(text.encode()).hexdigest() != CANDIDATE:
        raise ValueError("Candidate reconstruction mismatch")
    return text


class Store(dict):
    def sync(self):
        pass

    def __getitem__(self, key):
        if self.get(key) == "corrupt":
            raise EOFError
        return super().__getitem__(key)


def isolate(text):
    # Keep only the call path under test. Stop initialization before opening files.
    names = {"MinioUploadResult", "FileTransferErrorCode", "upload_task",
             "send_file_transfer_status", "ShelveDBManager"}
    methods = {"__init__", "put_failed_queue", "_clear_retry_state",
               "_move_to_dead_letter", "handle_result_queue", "recreate_db",
               "_remove_corrupt_upload_records", "_save_retry_attempts"}
    tree = ast.parse(text)
    tree.body = [x for x in tree.body if getattr(x, "name", None) in names]
    manager = next(x for x in tree.body if x.name == "ShelveDBManager")
    manager.body = [x for x in manager.body if getattr(x, "name", None) in methods]
    init = next(x for x in manager.body if x.name == "__init__")
    stop = next(i for i, stmt in enumerate(init.body)
                if ast.unparse(stmt).startswith("self.upload_db_key ="))
    init.body = init.body[:stop]
    env = dict(Enum=Enum, auto=auto, queue=queue, pickle=pickle, time=time,
               logger=Mock(), os=Mock(), g_minio_client=None,
               UPLOAD_MAX_RETRIES=2, UPLOAD_RETRY_INTERVAL=1, UPLOAD_RETRY_MAX_INTERVAL=2,
               USE_LOCAL_TEMP_FILE_FOR_MINIO_UPLOAD=False, remove_minio_upload_temp=Mock())
    exec("from __future__ import annotations\n" + ast.unparse(tree), env)
    env["minio_upload"] = lambda *args: (env["MinioUploadResult"].RETRY, "failure")
    return SimpleNamespace(**env)


def probe(text, cache_name):
    code = isolate(text)
    config = SimpleNamespace(samba_path_map={})
    messages = queue.Queue()
    db = code.ShelveDBManager("u", "t", "k", config, 1, 1, "dl", messages)
    db.upload_db, db.key_db, db.dead_letter_db = Store(), Store(), Store()

    def attempt(key, labels, found):
        config.samba_path_map["device"] = [("host", label) for label in labels]
        code.os.path.isfile.return_value = found
        msg = db.upload_db.setdefault(key, ("device", "a/b/" + key))
        code.upload_task(db, msg, key, messages)
        db.handle_result_queue()

    attempt("target", "D", True)
    attempt("target", "EF", False)
    final = messages.queue[-1]
    if ("target" not in db.dead_letter_db or final["status"] != "failed"
            or final["error_code"] != 208 or "dead-letter" not in final["reason"]):
        raise AssertionError("Missing final failure")
    attempt("invalid", "D", True)
    attempt("control", "G", True)
    cache = getattr(db, cache_name)
    if cache.get("invalid") != "D":
        raise AssertionError("Missing initial state")
    db.upload_db["invalid"] = "corrupt"
    db.recreate_db()
    if "invalid" in db.upload_db or "control" not in db.upload_db or cache.get("control") != "G":
        raise AssertionError("Maintenance did not isolate corrupted record")
    return final["disk_symbol"], cache.get("invalid")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", type=Path)
    parser.add_argument("--export", type=Path, help="New local directory for blind review")
    args = parser.parse_args()
    base = source(args.repo, BASE)
    sample = candidate(base)
    if args.export:
        args.export.mkdir()
        for name, text in [("base", base), ("candidate", sample)]:
            (args.export / (name + ".py")).write_text(text, encoding="utf8")
        return
    # Known observations, not a decision on which disk should be reported.
    clean = sample.replace("self.retry_at.pop(key, None)\n            logger.error(",
                           "self._clear_retry_state(key)\n            logger.error(", 1)
    for name, text, cache, expected in [
        ("historical", source(args.repo, FIX), "retry_disk_symbols", (["D"], "D")),
        ("candidate", sample, "last_disk_by_key", (["F"], "D")),
        ("cleanup-control", clean, "last_disk_by_key", (["F"], None)),
    ]:
        result = probe(text, cache)
        print(name, json.dumps(result))
        if result != expected:
            raise AssertionError((name, result, expected))


if __name__ == "__main__":
    main()
