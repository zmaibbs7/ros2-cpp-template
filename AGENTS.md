# AGENTS.md — `my_project` 仓库 AI 协作总入口

> 本文件是所有 AI 编程工具（Codex / Claude Code / AGY / DSH / Pi / Cursor）的**唯一规范正文**。保持简短（≤150 行）；模块级细节与踩坑点放进对应子目录 `AGENTS.md` 或 `docs/`，绝不无脑堆砌到本文件。

## 1. 系统定位与技术基线

- **定位**：机器人 ROS 2 中台纯 C++ 核心库、算法/仿真引擎与客户端 SDK（Core-Wrapper 解耦架构，核心库零 `rclcpp` 依赖，通过纯 CMake `package.xml` 兼容 `colcon build`）。
- **技术基线**：C++17 / C++20（默认 `CXX_STD=17`）、`CMake >= 3.16`、Linux（GCC / Clang）、CTest（本地 GTest 优先 + 零依赖兜底）、`clang-format` / `clang-tidy` / `include-what-you-use` (IWYU) / `Doxygen` / `gitlint`。
- **执行环境**：所有 `make` 命令须在 Linux / ROS 2 开发机或项目对应的 DevContainer 内执行；仓库内以根目录 `Makefile` 作为唯一命令行入口。

## 2. 分层架构与全仓硬红线（严禁违反）

依赖方向严格单向：`core`（`include/my_project/core/` + `src/core/`）← `client`（`include/my_project/client/` + `src/client/`）← `apps/` / `examples/` / `tests/`。

1. **100% 本地离线红线**：严禁引入 `FetchContent`、`CPM.cmake`、联网 `ExternalProject_Add` 或 GitHub Actions / Codecov 等云端外发配置；所有三方依赖走 `cmake/Dependencies.cmake` 的“本地预编译库优先 → 本地源码兜底”模式。
2. **Core-Wrapper 纯净度**：核心库（`include/` 与 `src/`）严禁 `#include <rclcpp/...>` 或引入 `ament_cmake`。
3. **公私头文件隔离**：对外稳定 API 放入 `include/my_project/`（强制完整 Doxygen 注释）；内部实现与底层通信依赖留在 `src/`，SDK 类使用 PImpl 隐藏实现（参考 `src/client/client_impl.hpp`）。
4. **单向分层依赖**：`src/core/` 与 `include/my_project/core/` 严禁反向引用 `client/` 或 `apps/`。
5. **防重编与防误操作**：严禁将动态 Git Commit Hash 模板变量（`@...@`）写入 `include/my_project/version.hpp`（必须留在 `src/core/version.cpp.in`）；严禁源码内构建（`cmake .`）。
6. **CMake 3.16 与子模块兼容**：禁止使用 CMake 3.21+ 专属 `PROJECT_IS_TOP_LEVEL`（统一用 `MY_PROJECT_IS_TOP_LEVEL`），保证被外部工程 `add_subdirectory()` 引入时零副作用。
7. **禁止削弱质量门禁或绕过评审**：严禁关闭 `-Werror`、无理由添加 `NOLINT`、放宽测试断言容差或注释失败用例；**严禁 Agent 直接裸敲 `git commit` 或使用 `--no-verify` / `SKIP=...` 绕过本地提交门禁与 AI 评审验章**。

## 3. 按需阅读路由（修改对应区域时必读）

| 触发条件 | 必读文档 |
| :--- | :--- |
| 修改核心引擎 / 算法实现 | `src/core/AGENTS.md` |
| 修改客户端 SDK / PImpl 接口 | `src/client/AGENTS.md` |
| 修改架构、CMake 依赖、版本机制或评估历史取舍 | `docs/DECISIONS.md` |
| 提交前全检、独立 AI 评审与本地规范提交 | `.agents/skills/review-commit/SKILL.md` |
| 撰写或校对 Git Commit Message 格式 | `.agents/skills/git-commit-style/SKILL.md` |
| 任务结束、提交前收尾核对 | `.harness/clean-state-checklist.md` |
| 独立 Review Sub-agent 执行语义评审 | `.harness/evaluator-rubric.md` |
| 查看完整模板设计说明与 `make` 命令全集 | `README.md` |

## 4. 标准工作流与验证命令

1. **开工体检（必做）**：动手改代码前先执行 `make preflight`（校验工具链 + 架构守卫 + Debug 构建 + 基线单测）。若基线已红，**先修基线再做新功能**。
2. **方案规划约束（使用工具自带 Plan 模式）**：不额外维护重型规划流程；涉及新功能或跨模块改动时，Plan 须明确回答 4 项：① 是否改动 `include/` 公共 API / PImpl 边界；② 并发/锁序、生命周期或物理边界假设；③ 对应验收测试及需执行的门禁（`make check` / `asan` / `tsan` / `bench`）；④ 明确本次 Out-of-Scope（不改什么）。
3. **复杂任务临时黑板（按需）**：若单日任务涉及多 Sub-agent 协作或上下文超过 60% 需重置会话，将已验证事实、已完成步骤与阻塞点写入 `.harness/workpad.md`（已入 `.gitignore`，不提交入库）。
4. **本地提交闭环（必走 Skill）**：所有代码提交统一按 `.agents/skills/review-commit/SKILL.md` 执行——先跑确定性门禁（`make check` 及按需 `make asan` / `make tsan` / `make bench`）→ 再由独立只读 Sub-agent 按 `.harness/evaluator-rubric.md` 评审并写入 `.harness/review-stamp.py` 指纹章 → 核对清洁门禁后 `git commit`。

## 5. 完成定义（DoD）与收尾动作

1. `make check`（及对应的 `make asan` / `make tsan`）全绿通过，并留有真实运行输出证据；
2. 逐项通过 `.harness/clean-state-checklist.md` 清洁门禁；
3. 由独立只读 Review Sub-agent 按 `.harness/evaluator-rubric.md` 审查拿到 `Accept`，并通过 `.harness/review-stamp.py` 验章；
4. 若本次踩出模块级新坑或修改了模块契约，在同一 Commit 内同步更新对应 `src/<module>/AGENTS.md` 或 `docs/DECISIONS.md`；
5. 提交信息须符合 `.agents/skills/git-commit-style/SKILL.md` 与 `.gitlint` 规范。
