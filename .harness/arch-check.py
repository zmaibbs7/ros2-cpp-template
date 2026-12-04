#!/usr/bin/env python3
"""Repository-level architecture & invariant guard for my_project.

Zero external dependencies (Python 3 stdlib only, 100% offline).
Every violation is emitted in ERROR / WHY / FIX format so both humans and
AI coding agents can self-repair deterministically.
"""

from __future__ import annotations

import os
import pathlib
import re
import sys
from typing import List, Tuple

ROOT = pathlib.Path(__file__).resolve().parent.parent
PKG_NAME = "my_project"
PKG_UPPER = "MY_PROJECT"

SKIP_DIRS = {".git", "build", "install", "log", ".cache"}
CPP_EXTS = {".h", ".hpp", ".c", ".cc", ".cpp"}
KNOWN_TOP_FILES = {
    "AGENTS.md",
    "CLAUDE.md",
    "README.md",
    "Makefile",
    "CMakeLists.txt",
    "CMakePresets.json",
    "package.xml",
    ".pre-commit-config.yaml",
    ".clang-format",
    ".clang-tidy",
    ".iwyu.imp",
    ".gitlint",
    ".gitignore",
}
KNOWN_PREFIXES = (
    "src/",
    "include/",
    "docs/",
    ".harness/",
    ".agents/",
    ".claude/",
    "cmake/",
    "apps/",
    "tests/",
    "benchmarks/",
    "examples/",
)
IGNORED_DOC_PATHS = {
    ".harness/workpad.md",
}

Violation = Tuple[str, str, str]  # (error, why, fix)


def iter_files(base: pathlib.Path, exts: set[str] | None = None) -> List[pathlib.Path]:
    if not base.exists():
        return []
    result: List[pathlib.Path] = []
    for path in sorted(base.rglob("*")):
        if not path.is_file():
            continue
        if any(part in SKIP_DIRS for part in path.relative_to(ROOT).parts):
            continue
        if exts is None or path.suffix in exts:
            result.append(path)
    return result


def iter_cmake_files() -> List[pathlib.Path]:
    files: List[pathlib.Path] = []
    for path in sorted(ROOT.rglob("*")):
        if not path.is_file():
            continue
        if any(part in SKIP_DIRS for part in path.relative_to(ROOT).parts):
            continue
        if path.name == "CMakeLists.txt" or (
            path.parent.name == "cmake" and path.suffix in {".cmake", ".in"}
        ):
            files.append(path)
    return files


def rel(path: pathlib.Path) -> str:
    return path.relative_to(ROOT).as_posix()


def strip_cmake_comment(line: str) -> str:
    return line.split("#", 1)[0]


def strip_cpp_line_comment(line: str) -> str:
    return line.split("//", 1)[0]


def check_offline_policy(violations: List[Violation]) -> None:
    """Rule 1: 100% offline build; forbid cloud CI & online dependency fetchers."""
    forbidden_cloud = [
        ROOT / ".github" / "workflows",
        ROOT / "codecov.yml",
        ROOT / ".codecov.yml",
    ]
    for target in forbidden_cloud:
        if target.exists():
            violations.append(
                (
                    f"禁止引入云端外发配置: {rel(target)}",
                    "本仓库遵循 100% 企业内网离线合规红线（见 docs/DECISIONS.md ADR-001），严禁引入第三方云端 CI 或度量上传服务。",
                    f"删除 {rel(target)}，内部流水线请直接复用 `make check` / `make asan` / `make tsan`。",
                )
            )

    fetch_re = re.compile(
        r"\b(FetchContent_(Declare|MakeAvailable|Populate)|CPMAddPackage)\b|CPM\.cmake"
    )
    ext_proj_re = re.compile(r"\bExternalProject_Add\b")
    net_url_re = re.compile(r"(https?://|git@)")

    for cm in iter_cmake_files():
        lines = cm.read_text(encoding="utf-8", errors="ignore").splitlines()
        code_lines = [strip_cmake_comment(l) for l in lines]
        for idx, code in enumerate(code_lines, start=1):
            m = fetch_re.search(code)
            if m:
                violations.append(
                    (
                        f"{rel(cm)}:{idx} 检测到联网依赖拉取语法 `{m.group(0)}`",
                        "配置期联网拉取违反企业 100% 离线构建红线（ADR-001）。",
                        "改用 `cmake/Dependencies.cmake` 中的本地预编译库优先 + 本地受控源码兜底模式。",
                    )
                )
        joined = "\n".join(code_lines)
        if ext_proj_re.search(joined) and net_url_re.search(joined):
            violations.append(
                (
                    f"{rel(cm)} 检测到带远程 URL 的 ExternalProject_Add",
                    "禁止在构建配置期从外部网络拉取源码（ADR-001）。",
                    "将三方依赖预编译至本地路径或放入受控本地源码目录，通过 `cmake/Dependencies.cmake` 接入。",
                )
            )


def check_core_wrapper_purity(violations: List[Violation]) -> None:
    """Rule 2: Keep core library (include/ & src/) 100% pure C++ without rclcpp/ament."""
    ros_inc_re = re.compile(
        r'^\s*#\s*include\s*[<"]\s*(rclcpp|rclcpp_lifecycle|rclcpp_components|ament_index_cpp)(/|[>"])'
    )
    for base in (ROOT / "include", ROOT / "src"):
        for fpath in iter_files(base, CPP_EXTS):
            for idx, line in enumerate(
                fpath.read_text(encoding="utf-8", errors="ignore").splitlines(), start=1
            ):
                code = strip_cpp_line_comment(line)
                m = ros_inc_re.search(code)
                if m:
                    violations.append(
                        (
                            f"{rel(fpath)}:{idx} 核心库禁止直接引入 ROS 2 头文件 `{m.group(1)}`",
                            "本模板遵循 Core-Wrapper 解耦架构（ADR-002），核心库必须保持纯标准 C++ 以支持脱离 ROS 2 独立测试与高速增量编译。",
                            "将 ROS 2 Node/Topic 封装移至下游独立 Wrapper 仓库，通过 `find_package("
                            + PKG_NAME
                            + ")` 链接本库。",
                        )
                    )

    ros_pkg_re = re.compile(r"\bfind_package\s*\(\s*(rclcpp|ament_cmake)\b")
    for cm in (ROOT / "CMakeLists.txt", ROOT / "src" / "CMakeLists.txt"):
        if not cm.exists():
            continue
        for idx, line in enumerate(
            cm.read_text(encoding="utf-8", errors="ignore").splitlines(), start=1
        ):
            m = ros_pkg_re.search(strip_cmake_comment(line))
            if m:
                violations.append(
                    (
                        f"{rel(cm)}:{idx} 核心 CMake 禁止引入 `{m.group(1)}`",
                        "纯 CMake 版 `package.xml` 已支持 colcon 编排，核心库不得耦合 ament_cmake/rclcpp（ADR-002）。",
                        "移除该 `find_package`，保持原生 CMake 目标导出。",
                    )
                )


def check_layering_and_headers(violations: List[Violation]) -> None:
    """Rule 3: Enforce public/private header isolation, core<-client layering, and version.hpp stability."""
    private_leak_re = re.compile(r'^\s*#\s*include\s*[<"].*(_impl\.h|_impl\.hpp|(^|/)src/)')
    for hdr in iter_files(ROOT / "include", {".h", ".hpp"}):
        for idx, line in enumerate(
            hdr.read_text(encoding="utf-8", errors="ignore").splitlines(), start=1
        ):
            if private_leak_re.search(strip_cpp_line_comment(line)):
                violations.append(
                    (
                        f"{rel(hdr)}:{idx} 公共头文件泄露私有实现头文件",
                        "公共目录 `include/` 对下游完全可见，引入私有头会破坏封装边界与 ABI 稳定性。",
                        "使用前向声明 + PImpl 将私有头收敛到 `src/` 内的 `.cpp` / `*_impl.hpp` 中。",
                    )
                )

    reverse_dep_re = re.compile(
        rf'^\s*#\s*include\s*[<"]\s*({re.escape(PKG_NAME)}/client/|client/|apps/)'
    )
    for base in (ROOT / "include" / PKG_NAME / "core", ROOT / "src" / "core"):
        for fpath in iter_files(base, CPP_EXTS):
            for idx, line in enumerate(
                fpath.read_text(encoding="utf-8", errors="ignore").splitlines(), start=1
            ):
                m = reverse_dep_re.search(strip_cpp_line_comment(line))
                if m:
                    violations.append(
                        (
                            f"{rel(fpath)}:{idx} 底层 `core` 禁止反向依赖上层 `{m.group(1)}`",
                            "架构分层要求严格单向依赖：`core` <- `client` <- `apps/`。",
                            "将共享数据结构下沉至 `include/"
                            + PKG_NAME
                            + "/core/`，或把编排调用移至 `src/client/` / `apps/`。",
                        )
                    )

    version_hpp = ROOT / "include" / PKG_NAME / "version.hpp"
    if version_hpp.exists():
        placeholder_re = re.compile(r"@[A-Z0-9_]+@")
        for idx, line in enumerate(
            version_hpp.read_text(encoding="utf-8", errors="ignore").splitlines(), start=1
        ):
            m = placeholder_re.search(line)
            if m:
                violations.append(
                    (
                        f"{rel(version_hpp)}:{idx} 公共头文件禁止包含动态构建占位符 `{m.group(0)}`",
                        "在 `version.hpp` 注入动态 Git Commit Hash 会导致每次提交触发全工程与下游重编雪崩（ADR-004）。",
                        "保持 `version.hpp` 纯静态声明，将动态占位符留在 `src/core/version.cpp.in`。",
                    )
                )


def check_cmake_baseline(violations: List[Violation]) -> None:
    """Rule 4: Preserve CMake 3.16 compatibility (forbid CMake 3.21+ PROJECT_IS_TOP_LEVEL)."""
    top_level_re = re.compile(r"\bPROJECT_IS_TOP_LEVEL\b")
    for cm in iter_cmake_files():
        for idx, line in enumerate(
            cm.read_text(encoding="utf-8", errors="ignore").splitlines(), start=1
        ):
            if top_level_re.search(strip_cmake_comment(line)):
                violations.append(
                    (
                        f"{rel(cm)}:{idx} 使用了 CMake 3.21+ 专属变量 `PROJECT_IS_TOP_LEVEL`",
                        "本模板最低支持基线为 CMake 3.16（ADR-003），在 Ubuntu 20.04 等环境会静默失效。",
                        f"替换为顶层已定义的兼容守卫变量 `{PKG_UPPER}_IS_TOP_LEVEL`。",
                    )
                )


def check_agents_doc_routes(violations: List[Violation]) -> None:
    """Rule 5: Ensure every repo path referenced in AGENTS.md files exists (no stale routes)."""
    agents_files = [ROOT / "AGENTS.md"] + [
        p for p in iter_files(ROOT / "src") if p.name == "AGENTS.md"
    ]
    backtick_re = re.compile(r"`([^`\n]+)`")

    for doc in agents_files:
        if not doc.exists():
            continue
        for idx, line in enumerate(
            doc.read_text(encoding="utf-8", errors="ignore").splitlines(), start=1
        ):
            for match in backtick_re.finditer(line):
                token = match.group(1).strip()
                if (
                    not token
                    or " " in token
                    or "*" in token
                    or "<" in token
                    or ">" in token
                    or "..." in token
                    or token.startswith("build/")
                    or token in IGNORED_DOC_PATHS
                ):
                    continue
                is_known = token in KNOWN_TOP_FILES or token.startswith(KNOWN_PREFIXES)
                if not is_known:
                    continue
                target = ROOT / token.rstrip("/")
                if not target.exists():
                    violations.append(
                        (
                            f"{rel(doc)}:{idx} 路由路径不存在: `{token}`",
                            "过时或失效的 `AGENTS.md` 路由会误导 Agent 盲目搜索或基于错误路径做假设。",
                            f"修正 `{rel(doc)}` 中的路径引用，或补齐对应的目标文件/目录。",
                        )
                    )


def check_skill_symlink(violations: List[Violation]) -> None:
    """Rule 6: Keep .claude/skills as a relative symlink to .agents/skills for Codex/AGY/Claude Code parity."""
    agents_skills = ROOT / ".agents" / "skills"
    claude_skills = ROOT / ".claude" / "skills"
    if not agents_skills.exists():
        return
    expected_link = "../.agents/skills"
    is_valid_rel_link = (
        claude_skills.is_symlink()
        and os.readlink(claude_skills) == expected_link
        and claude_skills.resolve() == agents_skills.resolve()
    )
    if not is_valid_rel_link:
        violations.append(
            (
                f"`.claude/skills` 缺失或未作为相对软链指向 `{expected_link}`",
                "本仓库以 `.agents/skills/` 为唯一 Skill 正文（Codex / AGY 原生识别），通过相对路径软链零重复兼容 Claude Code 并避免跨机器绝对路径死链。",
                f"在仓库根目录执行 `mkdir -p .claude && ln -sfn {expected_link} .claude/skills`。",
            )
        )


def main() -> int:
    violations: List[Violation] = []
    check_offline_policy(violations)
    check_core_wrapper_purity(violations)
    check_layering_and_headers(violations)
    check_cmake_baseline(violations)
    check_agents_doc_routes(violations)
    check_skill_symlink(violations)

    if violations:
        print(f"[FAIL] arch-check 发现 {len(violations)} 项架构红线违规：\n")
        for idx, (err, why, fix) in enumerate(violations, start=1):
            print(f"  {idx}. [ERROR] {err}")
            print(f"     [WHY]   {why}")
            print(f"     [FIX]   {fix}\n")
        return 1

    print("[OK] arch-check 通过（离线红线 / Core-Wrapper 解耦 / 分层边界 / CMake 3.16 / AGENTS 路由 / Skill 软链）。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
