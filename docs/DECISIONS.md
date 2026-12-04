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
