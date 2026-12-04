---
name: git-commit-style
description: >-
  Author, format, and validate Git commit messages following this repository's
  Conventional Commits + Chris Beams + C++/ROS 2 standard aligned with .gitlint.
  Use when drafting, rewriting, or reviewing a Git commit message.
---

# `git-commit-style` — Git 提交信息规范

本规范融合 **Conventional Commits 1.0.0**、**Chris Beams 七大法则**与 **C++ / ROS 2 工程实践**，与仓库 `.gitlint` 机械门禁严格对齐。

## 1. 标准格式

```text
<type>(<scope>)[!]: <subject>

[optional body: explain WHAT changed and WHY, not HOW]

[optional footer(s): BREAKING CHANGE / Refs / Fixes]
```

## 2. 允许的 `type`（与 `.gitlint` 一一对应）

| `type` | 用途 | SemVer 影响 |
| :--- | :--- | :---: |
| `feat` | 新增面向用户或下游的功能 / 公共 API | `MINOR` |
| `fix` | 修复 Bug、内存/生命周期缺陷、竞态或数值边界问题 | `PATCH` |
| `perf` | 性能优化（不改变对外语义） | `PATCH` |
| `refactor` | 内部重构（既不新增功能也不修 Bug） | — |
| `docs` | 仅文档或 `include/` 公共头 Doxygen 注释变更 | — |
| `test` | 新增或修正单元测试、集成测试或回归测试 | — |
| `build` | 构建系统（`CMakeLists.txt`、`cmake/`、`package.xml`、依赖探测） | — |
| `ci` | 内网 CI 流水线、构建镜像或自动化检查配置 | — |
| `style` | 纯格式调整（`clang-format` / 空白，零语义变更） | — |
| `chore` | 工程杂务、Harness / Skill、Git 钩子或辅助脚本维护 | — |
| `revert` | 回滚历史提交（Body 须注明被回滚 Commit Hash 与原因） | 视原提交 |

## 3. 推荐 `scope`（小写，派生项目可按模块扩展）

- 代码层：`core`、`client`、`apps`、`examples`
- 验证与文档：`tests`、`bench`、`docs`
- 工程与治理：`cmake`、`deps`、`packaging`、`harness`、`ci`、`iwyu`
- 跨全仓改动可省略 `(<scope>)`（如 `chore: initialize repository`）。

## 4. 核心写作规则

1. **标题行（Header）**
   - 统一英文，总长度 **≤ 72 字符**（建议 ≤ 60）；
   - `<subject>` 使用**祈使语气动词原形**（`add` / `fix` / `prevent` / `remove`，禁过去式 `added`/`fixed`）；
   - `<subject>` **首字母小写、末尾不加句号**，禁止 Gitmoji 与笼统词（`update code`、`fix bug`、`WIP`）。
2. **正文（Body）**
   - 与标题空一行，每行 **≤ 100 字符**（对齐 `.gitlint`）；
   - `feat`、`fix`、`perf`、`refactor` 及破坏性变更**必须写正文**；极简 `docs` / `style` / `chore` 可省略；
   - 重点写 **WHY（动机、根因、取舍）** 与影响范围，不要逐行复述 diff；涉及内存/并发/热路径时附 1 行验证结论（如 `Verified with make check && make tsan`）。
3. **破坏性变更（Public API / ABI）**
   - 凡破坏 `include/` 公共头文件源码兼容或二进制 ABI 兼容，**必须**在 `type(scope)` 后加 `!`，并在 Footer 写明迁移方式：
     ```text
     BREAKING CHANGE: <破坏内容、影响范围与下游迁移方法>
     ```
4. **Footer 与原子性**
   - 关联单号放 Footer：`Refs: #123` 或 `Fixes: #456`（不塞进标题）；内网项目不强制 `Signed-off-by`；
   - 严禁写入 AI 归属免责声明或敏感内网地址；
   - **单提交原子性**：一个 Commit 只做一件逻辑完整的事，不混杂无关重构或格式改动。

## 5. 正反示例

**Bad**（缺 scope、过去式、含糊、带句号、无 WHY）：
```text
fix: fixed bug in engine.
```

**Good**：
```text
fix(core): clamp acceleration input when dt is non-positive

Negative or zero step_dt previously propagated NaN velocity into downstream
motion controllers. Reject non-positive dt early and preserve the last valid
state instead of silently integrating invalid steps.

Verified with make check && make asan.
Fixes: #42
```

## 6. 提交前 5 秒自检

- [ ] `type` 在允许列表中，且 `scope` 与实际改动范围一致？
- [ ] 标题 ≤ 72 字符、祈使语气、首字母小写、无句号、无 Emoji？
- [ ] 正文是否说清了 **WHY**（而非复述代码怎么改）且每行 ≤ 100 字符？
- [ ] 若改动破坏了 `include/` 公共 API / ABI，是否已加 `!` 与 `BREAKING CHANGE:`？
