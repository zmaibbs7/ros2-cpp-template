#!/usr/bin/env python3
"""include-what-you-use (IWYU) runner for my_project.

Zero external dependencies (Python 3 stdlib only, 100% offline).
Reads compile_commands.json, selects target translation units (incremental or
full), filters out third-party subprojects, and invokes include-what-you-use in
parallel with consistent project flags.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
import pathlib
import shlex
import shutil
import subprocess
import sys
from typing import Dict, List, Optional, Sequence, Set, Tuple

ROOT = pathlib.Path(__file__).resolve().parent.parent
PROJECT_SUBDIRS = ("src", "apps", "tests", "benchmarks", "examples")
EXCLUDED_PATH_PARTS = {"third_party", "_deps", "CMakeFiles", "googletest", "benchmark"}
HEADER_EXTS = {".h", ".hpp", ".hh", ".hxx"}
SOURCE_EXTS = {".c", ".cc", ".cpp", ".cxx"}
CCACHE_WRAPPERS = {"ccache", "sccache", "distcc"}


def detect_iwyu_supports_cxx17ns(iwyu_bin: str) -> bool:
    """Return True if include-what-you-use supports the --cxx17ns option."""
    try:
        proc = subprocess.run(
            [iwyu_bin, "-Xiwyu", "--help"],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            check=False,
        )
        return "--cxx17ns" in (proc.stdout or "")
    except OSError:
        return False


def is_relative_to(path: pathlib.Path, base: pathlib.Path) -> bool:
    """Python 3.8-compatible equivalent of Path.is_relative_to."""
    try:
        path.relative_to(base)
        return True
    except ValueError:
        return False


def display_path(path: pathlib.Path) -> str:
    """Return path relative to repository ROOT when possible."""
    try:
        return path.relative_to(ROOT).as_posix()
    except ValueError:
        return path.as_posix()


def resolve_entry_file(entry: Dict[str, object]) -> pathlib.Path:
    """Resolve the source file path of a compile_commands.json entry."""
    raw_file = pathlib.Path(str(entry["file"]))
    if not raw_file.is_absolute():
        raw_file = pathlib.Path(str(entry["directory"])) / raw_file
    return raw_file.resolve()


def is_project_tu(file_path: pathlib.Path, build_dir: pathlib.Path) -> bool:
    """Return True if file_path belongs to this project (excluding third-party subprojects)."""
    # Exclude third-party / CMake internal subtrees under ROOT or build_dir
    for base in (ROOT, build_dir):
        if is_relative_to(file_path, base):
            rel_parts = set(file_path.relative_to(base).parts)
            if rel_parts & EXCLUDED_PATH_PARTS:
                return False

    # Project source files under src/, apps/, tests/, benchmarks/, examples/
    for subdir in PROJECT_SUBDIRS:
        if is_relative_to(file_path, ROOT / subdir):
            return True

    # Generated project sources under <build_dir>/src/ (e.g. build/debug/src/version.cpp)
    for subdir in PROJECT_SUBDIRS:
        if is_relative_to(file_path, build_dir / subdir):
            return True

    return False


def is_src_tu(file_path: pathlib.Path, build_dir: pathlib.Path) -> bool:
    """Return True if file_path is a translation unit belonging to src/."""
    return is_relative_to(file_path, ROOT / "src") or is_relative_to(
        file_path, build_dir / "src"
    )


def load_compile_commands(
    build_dir: pathlib.Path,
) -> Tuple[Dict[pathlib.Path, Dict[str, object]], Dict[pathlib.Path, Dict[str, object]]]:
    """Load compile_commands.json and return (all_entries_map, project_entries_map)."""
    db_path = build_dir / "compile_commands.json"
    if not db_path.is_file():
        print(
            f"[ERROR] 未找到编译数据库: {display_path(db_path)}（请先执行 `make build` 或通过 --build-dir 指定有效构建目录）。"
        )
        sys.exit(1)

    try:
        raw_data = json.loads(db_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"[ERROR] 无法解析编译数据库 {display_path(db_path)}: {exc}")
        sys.exit(1)

    if not isinstance(raw_data, list):
        print(f"[ERROR] 编译数据库格式异常（期望 JSON 数组）: {display_path(db_path)}")
        sys.exit(1)

    all_entries: Dict[pathlib.Path, Dict[str, object]] = {}
    project_entries: Dict[pathlib.Path, Dict[str, object]] = {}

    for entry in raw_data:
        if not isinstance(entry, dict) or "file" not in entry or "directory" not in entry:
            continue
        file_path = resolve_entry_file(entry)
        if file_path not in all_entries:
            all_entries[file_path] = entry
        if is_project_tu(file_path, build_dir) and file_path not in project_entries:
            project_entries[file_path] = entry

    return all_entries, project_entries


def detect_git_changed_files() -> List[pathlib.Path]:
    """Detect modified/added C/C++ files via git diff against HEAD."""
    if not (ROOT / ".git").exists():
        return []

    cmd = [
        "git",
        "diff",
        "--name-only",
        "--diff-filter=ACMR",
        "HEAD",
        "--",
        "include",
        "src",
        "apps",
        "tests",
        "benchmarks",
        "examples",
    ]
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(ROOT),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            check=False,
        )
    except OSError:
        return []

    if proc.returncode != 0:
        return []

    changed: List[pathlib.Path] = []
    for line in proc.stdout.splitlines():
        rel_str = line.strip()
        if not rel_str:
            continue
        candidate = (ROOT / rel_str).resolve()
        if candidate.suffix.lower() in (HEADER_EXTS | SOURCE_EXTS) and candidate.exists():
            changed.append(candidate)
    return changed


def resolve_user_file(raw: str) -> pathlib.Path:
    """Resolve a user-supplied file path relative to CWD or repository ROOT."""
    p = pathlib.Path(raw)
    if p.is_absolute():
        return p.resolve()
    cwd_candidate = (pathlib.Path.cwd() / p).resolve()
    if cwd_candidate.exists():
        return cwd_candidate
    return (ROOT / p).resolve()


def select_entries(
    *,
    all_mode: bool,
    explicit_files: Sequence[str],
    build_dir: pathlib.Path,
    all_entries: Dict[pathlib.Path, Dict[str, object]],
    project_entries: Dict[pathlib.Path, Dict[str, object]],
) -> List[Tuple[pathlib.Path, Dict[str, object]]]:
    """Determine which translation units to analyze with IWYU."""
    if all_mode:
        return sorted(project_entries.items(), key=lambda kv: display_path(kv[0]))

    target_files: List[pathlib.Path] = []
    if explicit_files:
        target_files = [resolve_user_file(f) for f in explicit_files]
    else:
        target_files = detect_git_changed_files()
        if not target_files:
            print("[INFO] 未检测到变更的 C/C++ 文件，改用全量工程编译单元扫描...")
            return sorted(project_entries.items(), key=lambda kv: display_path(kv[0]))

    selected: Dict[pathlib.Path, Dict[str, object]] = {}
    expand_all_project = False
    expand_src_project = False

    for fpath in target_files:
        suffix = fpath.suffix.lower()
        if suffix in HEADER_EXTS:
            if is_relative_to(fpath, ROOT / "src"):
                expand_src_project = True
            else:
                expand_all_project = True
        elif suffix in SOURCE_EXTS:
            if fpath in project_entries:
                selected[fpath] = project_entries[fpath]
            elif fpath in all_entries:
                selected[fpath] = all_entries[fpath]
            else:
                print(
                    f"[INFO] 跳过未在 compile_commands.json 中的源文件: {display_path(fpath)}"
                )
        else:
            print(f"[INFO] 跳过非 C/C++ 文件: {display_path(fpath)}")

    if expand_all_project:
        print(
            f"[INFO] 检测到公共/非 src 头文件变更，扩展分析全部 {len(project_entries)} 个工程编译单元。"
        )
        selected.update(project_entries)
    elif expand_src_project:
        src_entries = {
            p: e for p, e in project_entries.items() if is_src_tu(p, build_dir)
        }
        print(
            f"[INFO] 检测到 src/ 内部头文件变更，扩展分析 src/ 下 {len(src_entries)} 个工程编译单元。"
        )
        selected.update(src_entries)

    return sorted(selected.items(), key=lambda kv: display_path(kv[0]))


def build_iwyu_command(
    iwyu_bin: str,
    entry: Dict[str, object],
    mapping_file: Optional[pathlib.Path],
    use_cxx17ns: bool = True,
) -> List[str]:
    """Construct the include-what-you-use invocation from a compile_commands entry."""
    if "arguments" in entry and isinstance(entry["arguments"], list):
        raw_args = [str(a) for a in entry["arguments"]]
    elif "command" in entry:
        raw_args = shlex.split(str(entry["command"]))
    else:
        raise ValueError("compile_commands.json entry missing 'arguments' and 'command'")

    idx = 0
    while idx < len(raw_args) and pathlib.Path(raw_args[idx]).name in CCACHE_WRAPPERS:
        idx += 1
    # Strip the compiler executable (argv[0])
    if idx < len(raw_args):
        idx += 1
    compiler_args = raw_args[idx:]

    cmd: List[str] = [iwyu_bin]
    cmd.extend(compiler_args)
    cmd.extend(
        [
            "-Wno-unknown-warning-option",
            "-Wno-error=unknown-warning-option",
        ]
    )
    if mapping_file is not None:
        cmd.extend(["-Xiwyu", f"--mapping_file={mapping_file.as_posix()}"])
    if use_cxx17ns:
        cmd.extend(["-Xiwyu", "--cxx17ns"])
    cmd.extend(
        [
            "-Xiwyu",
            f"--check_also={ROOT.as_posix()}/include/*",
            "-Xiwyu",
            f"--check_also={ROOT.as_posix()}/src/*",
        ]
    )
    return cmd


def has_iwyu_failure(returncode: int, output: str) -> bool:
    """Detect whether IWYU reported include issues or compilation errors.

    Handles both IWYU <=0.17 (exit 2 = clean, 1 = error, >2 = suggestions)
    and IWYU >=0.18 (exit 0 = clean, 1 = error; suggestions detected from output).
    """
    if returncode not in (0, 2):
        return True
    return (
        "should add these lines:" in output
        or "should remove these lines:" in output
        or "fatal error:" in output
        or ": error:" in output
        or "\nerror:" in output
        or output.startswith("error:")
    )


def run_single_tu(
    iwyu_bin: str,
    file_path: pathlib.Path,
    entry: Dict[str, object],
    mapping_file: Optional[pathlib.Path],
    use_cxx17ns: bool = True,
) -> Tuple[pathlib.Path, bool, int, str]:
    """Run include-what-you-use on a single translation unit."""
    cmd = build_iwyu_command(iwyu_bin, entry, mapping_file, use_cxx17ns=use_cxx17ns)
    workdir = str(entry["directory"])
    try:
        proc = subprocess.run(
            cmd,
            cwd=workdir,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            check=False,
        )
    except OSError as exc:
        return file_path, False, 1, f"Failed to execute include-what-you-use: {exc}\n"

    output = proc.stdout or ""
    passed = not has_iwyu_failure(proc.returncode, output)
    return file_path, passed, proc.returncode, output


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run include-what-you-use (IWYU) against project translation units."
    )
    parser.add_argument(
        "--build-dir",
        default="build/debug",
        help="Build directory containing compile_commands.json (default: build/debug)",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="Analyze all project translation units in compile_commands.json",
    )
    parser.add_argument(
        "--optional",
        action="store_true",
        help="Exit 0 with [SKIP] if include-what-you-use is not installed",
    )
    parser.add_argument(
        "--mapping",
        default=None,
        help="Path to IWYU .imp mapping file (default: <ROOT>/.iwyu.imp if present)",
    )
    parser.add_argument(
        "-j",
        "--jobs",
        type=int,
        default=os.cpu_count() or 4,
        help="Number of parallel IWYU jobs (default: CPU count)",
    )
    parser.add_argument(
        "files",
        nargs="*",
        help="Explicit C/C++ files to check (defaults to git changed files, or --all if none)",
    )
    return parser.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parse_args(argv)

    iwyu_bin = shutil.which("include-what-you-use")
    if iwyu_bin is None:
        if args.optional:
            print("[SKIP] 未检测到 include-what-you-use，跳过头文件依赖分析。")
            return 0
        print("[ERROR] 未找到 include-what-you-use")
        return 1

    if args.jobs < 1:
        print(f"[ERROR] --jobs 必须 >= 1，当前值: {args.jobs}")
        return 1

    build_dir_raw = pathlib.Path(args.build_dir)
    if not build_dir_raw.is_absolute():
        build_dir = (ROOT / build_dir_raw).resolve()
        if not (build_dir / "compile_commands.json").is_file():
            cwd_build_dir = (pathlib.Path.cwd() / build_dir_raw).resolve()
            if (cwd_build_dir / "compile_commands.json").is_file():
                build_dir = cwd_build_dir
    else:
        build_dir = build_dir_raw.resolve()

    mapping_file: Optional[pathlib.Path] = None
    if args.mapping is not None:
        candidate = resolve_user_file(args.mapping)
        if not candidate.is_file():
            print(f"[ERROR] 指定的 IWYU 映射文件不存在: {args.mapping}")
            return 1
        mapping_file = candidate
    else:
        default_mapping = ROOT / ".iwyu.imp"
        if default_mapping.is_file():
            mapping_file = default_mapping

    all_entries, project_entries = load_compile_commands(build_dir)
    selected = select_entries(
        all_mode=args.all,
        explicit_files=args.files,
        build_dir=build_dir,
        all_entries=all_entries,
        project_entries=project_entries,
    )

    if not selected:
        print("[INFO] 无可分析的编译单元，跳过 IWYU 检查。")
        return 0

    use_cxx17ns = detect_iwyu_supports_cxx17ns(iwyu_bin)
    max_workers = min(args.jobs, len(selected))
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = [
            executor.submit(
                run_single_tu, iwyu_bin, file_path, entry, mapping_file, use_cxx17ns
            )
            for file_path, entry in selected
        ]
        results = [f.result() for f in futures]

    failures = [r for r in results if not r[1]]
    if failures:
        print(
            f"[FAIL] IWYU 头文件依赖检查未通过（{len(failures)}/{len(results)} 个编译单元存在问题）：\n"
        )
        for file_path, _passed, returncode, output in failures:
            print(f"=== {display_path(file_path)} (exit={returncode}) ===")
            text = output.strip()
            if text:
                print(text)
            print()
        return 1

    print(f"[OK] IWYU 头文件依赖检查通过（共检查 {len(results)} 个编译单元）。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
