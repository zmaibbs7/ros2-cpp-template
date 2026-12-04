#!/usr/bin/env python3
"""Offline staged-diff hash stamp for mandatory local AI code review.

Zero external dependencies (Python 3 stdlib only, 100% offline).
Workflow:
  1. `review-commit` runs deterministic checks (`make check` / `asan` / `tsan`)
     and an isolated read-only AI review against `.harness/evaluator-rubric.md`.
  2. Upon `Accept`, `review-commit` records the SHA-256 of `git diff --cached`
     + current `HEAD` into `<git-dir>/.ai-review-stamp` via `--write`.
  3. `.pre-commit-config.yaml` runs `--verify` (~10ms, 100% offline) on every
     `git commit` to ensure the staged diff was reviewed and unmodified since.
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import pathlib
import subprocess
import sys
from typing import Tuple

STAMP_FILENAME = ".ai-review-stamp"


def run_git(args: list[str], binary: bool = False) -> Tuple[int, bytes | str, str]:
    proc = subprocess.run(
        ["git", *args],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    stderr_text = proc.stderr.decode("utf-8", errors="replace").strip()
    if binary:
        return proc.returncode, proc.stdout, stderr_text
    return proc.returncode, proc.stdout.decode("utf-8", errors="replace").strip(), stderr_text


def git_path(name: str) -> pathlib.Path:
    rc, out, err = run_git(["rev-parse", "--git-path", name])
    if rc != 0 or not isinstance(out, str) or not out:
        raise RuntimeError(f"无法定位 Git 内部路径 '{name}': {err}")
    return pathlib.Path(out)


def current_head() -> str:
    rc, out, _ = run_git(["rev-parse", "--verify", "HEAD"])
    if rc != 0 or not isinstance(out, str) or not out:
        return "EMPTY"
    return out


def staged_diff_sha256() -> Tuple[str, bool]:
    """Return (sha256_hex, has_staged_changes) for the current Git index."""
    rc, out, err = run_git(
        [
            "diff",
            "--cached",
            "--binary",
            "--no-ext-diff",
            "--no-textconv",
            "--no-color",
        ],
        binary=True,
    )
    if rc != 0 or not isinstance(out, bytes):
        raise RuntimeError(f"无法计算暂存区 diff: {err}")
    if not out:
        q_rc, _, q_err = run_git(["diff", "--cached", "--quiet", "--no-ext-diff"])
        if q_rc == 0:
            return "", False
        raise RuntimeError(f"检测到暂存区存在变更，但未能生成有效 diff 字节流: {q_err}")
    return hashlib.sha256(out).hexdigest(), True


def print_failure(error: str, why: str, fix: str) -> None:
    print(f"[FAIL] ai-review-stamp 校验未通过：\n", file=sys.stderr)
    print(f"  [ERROR] {error}", file=sys.stderr)
    print(f"  [WHY]   {why}", file=sys.stderr)
    print(f"  [FIX]   {fix}\n", file=sys.stderr)


def cmd_write(verdict: str, score: str) -> int:
    if verdict != "Accept":
        print_failure(
            f"拒绝盖章：评审裁决为 `{verdict}`，仅 `Accept` 允许写入评审凭证。",
            "未通过 `.harness/evaluator-rubric.md` 评审门槛的变更禁止提交。",
            "请先按评审意见修复代码并重新通过独立只读 AI 评审，拿到 `Accept` 后再盖章。",
        )
        return 1

    diff_hash, has_changes = staged_diff_sha256()
    if not has_changes:
        print_failure(
            "暂存区为空，无法生成评审指纹章。",
            "评审指纹章绑定 `git diff --cached` 精确内容，须先精准暂存待提交文件。",
            "先执行 `git add -- <files>` 暂存待提交变更，再执行评审与盖章。",
        )
        return 1

    stamp_file = git_path(STAMP_FILENAME)
    payload = {
        "verdict": verdict,
        "score": score,
        "head": current_head(),
        "staged_sha256": diff_hash,
        "created_at_utc": datetime.datetime.now(datetime.timezone.utc).strftime(
            "%Y-%m-%dT%H:%M:%SZ"
        ),
    }
    stamp_file.parent.mkdir(parents=True, exist_ok=True)
    stamp_file.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(
        f"[OK] 已写入本地 AI 评审指纹章：{stamp_file} "
        f"(verdict={verdict}, score={score}, sha256={diff_hash[:12]})"
    )
    return 0


def cmd_verify() -> int:
    # 合并提交（git merge）无需先走单次 AI 评审盖章，避免阻塞常规分支合并
    if git_path("MERGE_HEAD").exists():
        print("[INFO] 检测到合并提交（MERGE_HEAD），跳过 ai-review-stamp 校验。")
        return 0

    diff_hash, has_changes = staged_diff_sha256()
    if not has_changes:
        return 0

    head = current_head()
    stamp_file = git_path(STAMP_FILENAME)
    fix_hint = (
        "请通过 `.agents/skills/review-commit/SKILL.md` 完成本地机械门禁与独立只读 AI Review 后再提交；"
        "人类应急提交可使用 `SKIP=ai-review-stamp git commit`（AI Agent 严禁使用 SKIP 或 --no-verify）。"
    )

    if not stamp_file.exists():
        print_failure(
            "未检测到本地 AI 评审指纹章（.ai-review-stamp 缺失）。",
            "本仓库要求每次本地提交前先完成机械门禁与独立只读 AI 语义评审，防止漏审裸提交。",
            fix_hint,
        )
        return 1

    try:
        data = json.loads(stamp_file.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        print_failure(
            f"本地 AI 评审指纹章损坏或无法读取：{exc}",
            "无法确认当前暂存区变更是否经过有效评审。",
            fix_hint,
        )
        return 1

    if not isinstance(data, dict):
        print_failure(
            f"本地 AI 评审指纹章格式非法（期望 JSON 对象，实际为 {type(data).__name__}）。",
            "无法确认当前暂存区变更是否经过有效评审。",
            fix_hint,
        )
        return 1

    if data.get("verdict") != "Accept":
        print_failure(
            f"评审指纹章裁决为 `{data.get('verdict')}`，未达到 `Accept` 门槛。",
            "仅当独立评审裁决为 `Accept` 时才允许提交。",
            fix_hint,
        )
        return 1

    if data.get("head") != head:
        print_failure(
            f"评审指纹章已过期（记录 HEAD={str(data.get('head', ''))[:12]}，当前 HEAD={head[:12]}）。",
            "每次提交后 HEAD 都会推进，上一次提交的评审凭证不可跨提交复用。",
            fix_hint,
        )
        return 1

    if data.get("staged_sha256") != diff_hash:
        print_failure(
            "当前暂存区内容与 AI 评审时的代码指纹不一致。",
            "评审通过后若修改了代码或增删了暂存文件，旧评审结果自动失效。",
            fix_hint,
        )
        return 1

    score = data.get("score", "N/A")
    print(
        f"[OK] ai-review-stamp 校验通过（verdict=Accept, score={score}, sha256={diff_hash[:12]}）。"
    )
    return 0


def cmd_status() -> int:
    stamp_file = git_path(STAMP_FILENAME)
    if not stamp_file.exists():
        print(f"[INFO] 当前无本地评审指纹章（{stamp_file}）。")
        return 0
    print(stamp_file.read_text(encoding="utf-8").strip())
    return 0


def cmd_clear() -> int:
    stamp_file = git_path(STAMP_FILENAME)
    if stamp_file.exists():
        stamp_file.unlink()
        print(f"[OK] 已清理本地评审指纹章：{stamp_file}")
    else:
        print("[INFO] 无需清理：本地评审指纹章不存在。")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Offline staged-diff hash stamp for mandatory local AI review."
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--write", action="store_true", help="Write stamp for current staged diff")
    group.add_argument("--verify", action="store_true", help="Verify stamp matches staged diff")
    group.add_argument("--status", action="store_true", help="Show current local stamp")
    group.add_argument("--clear", action="store_true", help="Remove current local stamp")
    parser.add_argument("--verdict", default="", help="Review verdict (must be 'Accept' for --write)")
    parser.add_argument("--score", default="N/A", help="Rubric score summary, e.g. '9/10'")

    args = parser.parse_args()
    try:
        if args.write:
            return cmd_write(args.verdict, args.score)
        if args.verify:
            return cmd_verify()
        if args.status:
            return cmd_status()
        if args.clear:
            return cmd_clear()
    except RuntimeError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
