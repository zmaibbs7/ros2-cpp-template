# 架构决策日志（DECISIONS.md）

> 记录本仓库的关键设计决策（**做了什么 + WHY + 否决了什么备选方案**），防止后续新会话或新成员因不了解背景而把深思熟虑的架构折中误当作“待重构问题”改坏。

---

## ADR-001：100% 本地离线构建，拒绝 `FetchContent` / `CPM.cmake` 与云端 CI

- **状态**：Accepted
- **背景**：机器人中台项目运行在企业内网/离线工作站与容器环境中，存在严格的数据安全合规要求，且通用三方库已有内部预编译产物或受控源码仓。
- **决策**：所有依赖统一通过 `cmake/Dependencies.cmake` 采用“本地预编译动/静态库优先 → 本地受控源码目录回退”两级探测；仓库不内置任何 GitHub Actions / Codecov 等外发配置。
- **否决方案**：`CPM.cmake`、`FetchContent` 配置期联网拉取、第三方云端 CI 托管。
- **机械守卫**：`.harness/arch-check.py` 静态拦截联网依赖语法与云端 CI 配置。

## ADR-002：Core-Wrapper 解耦架构（纯 C++ 内核 + 纯 CMake 版 `package.xml`）

- **状态**：Accepted
- **背景**：核心算法/引擎若直接耦合 `rclcpp` 与 `ament_cmake`，会导致编译慢、难以脱离 ROS 2 独立跑单测和 Sanitizer、无法被非 ROS 进程直接复用。
- **决策**：核心库（`include/` + `src/`）保持 100% 纯标准 C++ 与原生 CMake；通过声明 `<build_type>cmake</build_type>` 的 `package.xml` 和本地 `build/COLCON_IGNORE` 实现与 `colcon build` 的无缝融合。
- **否决方案**：直接基于 `ament_cmake` 建包并在核心算法层调用 `rclcpp`。
- **机械守卫**：`.harness/arch-check.py` 拦截 `include/`、`src/` 及核心 `CMakeLists.txt` 中的 `rclcpp`/`ament_cmake` 引用。

## ADR-003：`Makefile` 兼容 CMake 3.16+，并与 `CMakePresets.json` 协同

- **状态**：Accepted
- **背景**：Ubuntu 20.04 等存量 ROS 2 开发环境默认 CMake 为 3.16，不支持 `CMakePresets.json` 命令行参数（需 3.20+）及 `PROJECT_IS_TOP_LEVEL`（需 3.21+）。
- **决策**：`Makefile` 使用 CMake 3.16 原生 `-S . -B build/<mode>` 驱动，顶层守卫统一使用兼容写法 `MY_PROJECT_IS_TOP_LEVEL`；同时维护参数一致的 `CMakePresets.json` 供现代 IDE（VS Code / CLion）读取。
- **否决方案**：强制升级全员 CMake 至 3.21+ 或在 `Makefile` 中直接调用 `cmake --preset`。
- **机械守卫**：`.harness/arch-check.py` 拦截 `PROJECT_IS_TOP_LEVEL`。

## ADR-004：`version.hpp` 与 `version.cpp.in` 动静分离

- **状态**：Accepted
- **背景**：若通过 `configure_file` 直接将动态 Git Commit Hash 写入公共头文件 `version.hpp`，每次 `git commit` 都会改变头文件内容，触发本仓及下游所有 ROS 2 节点全量重编雪崩。
- **决策**：`include/my_project/version.hpp` 保持纯静态声明；动态版本号与 Git Hash 注入到私有实现 `src/core/version.cpp.in`，每次提交仅重编单个 `.cpp` 并重链。
- **否决方案**：将 `@MY_PROJECT_GIT_COMMIT_HASH@` 直接生成到 `include/my_project/version.hpp`。
- **机械守卫**：`.harness/arch-check.py` 禁止 `include/my_project/version.hpp` 中出现 `@...@` 模板占位符。

## ADR-005：引入 IWYU（Include What You Use）双轨头文件依赖门禁

- **状态**：Accepted
- **背景**：C++ 仓库在长期演进中容易积累冗余 `#include` 与隐式传递依赖，既拖慢大型 ROS 2 工作空间的增量编译，又会在编译器/标准库升级或重构内部头文件时触发脆弱的编译破坏；但若在常规构建中无差别默认执行 IWYU，又会显著拖慢日常开发与 `colcon build`。
- **决策**：采用**离线脚本门禁 + 可选目标级 CMake 挂载**的双轨方案：
  1. 根目录维护 `.iwyu.imp` 映射文件，统一收敛标准库、三方库与本工程公私头文件映射规则，全程 100% 本地离线；
  2. 通过 `.harness/run-iwyu.py` 复用 `compile_commands.json` 调度 `include-what-you-use`，接入 `make iwyu` / `make iwyu-all`、`make check` 与 `.pre-commit-config.yaml`，实现变更文件的增量检查与提交前强拦截；
  3. 通过 `cmake/Iwyu.cmake` 提供默认关闭的 `MY_PROJECT_ENABLE_IWYU` 开关，按需以目标级 `CXX_INCLUDE_WHAT_YOU_USE` 属性仅挂载到本工程自有目标。
- **否决方案**：设置全局 `CMAKE_CXX_INCLUDE_WHAT_YOU_USE`（会污染本地源码回退编译的三方子目录及下游 `add_subdirectory` 工程）；在默认构建或 `colcon build` 中默认开启 IWYU（严重拉长日常编译耗时）。
- **机械守卫**：`make check`（含 `make iwyu`）与 `.pre-commit-config.yaml` 的本地 `iwyu` 钩子负责增量门禁，`make iwyu-all` 提供全量严格扫描；`.harness/arch-check.py` 同步校验顶层文件与头文件分层红线。

## ADR-006：跨工具 Skill 单一事实源与本地离线 AI 评审验章门禁

- **状态**：Accepted
- **背景**：团队同时使用 Codex、Claude Code 与 AGY，需要每次本地提交前先过确定性门禁再执行独立只读 AI 评审，且不破坏本仓库 100% 离线确定性提交红线。
- **决策**：
  1. 以 `.agents/skills/review-commit/SKILL.md` 作为开放标准唯一正文（Codex / AGY 原生发现），通过相对路径软链 `.claude/skills -> ../.agents/skills` 零重复兼容 Claude Code；
  2. 独立只读评审通过（`Accept`）后，由 `.harness/review-stamp.py --write` 记录当前 `HEAD` 与 `git diff --cached` 的 SHA-256 指纹至本地 `<git-dir>/.ai-review-stamp`；
  3. `.pre-commit-config.yaml` 仅运行 10ms 纯离线 `--verify` 验章，代码或 `HEAD` 变更即自动失效（人类应急提交可通过 `SKIP=ai-review-stamp` 放行而不跳过其他机械检查，AI Agent 严禁使用）。
- **否决方案**：在 Git `pre-commit` 钩子中直接调用特定厂商 CLI/LLM API（绑定单一工具、破坏离线红线、造成 AI 套娃与提交阻塞）；在 `.agents/` 与 `.claude/` 维护多份重复 Skill 正文。
- **机械守卫**：`.harness/arch-check.py` 守卫 `.claude/skills` 相对软链与 `AGENTS.md` 路由；`.pre-commit-config.yaml` 挂载 `ai-review-stamp` 验章钩子。
