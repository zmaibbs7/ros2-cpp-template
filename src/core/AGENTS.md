# `src/core` 模块规范与避坑说明

- **模块职责**：`my_project::core` 纯 C++ 核心算法、运动学/仿真引擎与基础状态管理。
- **对应公共头**：`include/my_project/core/`、`include/my_project/version.hpp`。

## 模块硬约束

1. **严禁向上层依赖**：不得 `#include` `my_project/client/`、`client/` 或 `apps/` 下的任何头文件，不得引入 `rclcpp` / `ament_cmake`。
2. **版本信息动静分离**：Git Commit Hash 等动态信息只允许在 `src/core/version.cpp.in` 中注入，绝不改动 `include/my_project/version.hpp` 引入 `@...@` 占位符。
3. **单位与时钟约定**：内部物理量统一使用 SI 单位（米、弧度、秒）；时间间隔计算使用 `std::chrono::steady_clock`，禁止 `system_clock`。
4. **性能与并发纪律**：
   - `Engine::step()` 等高频调用路径避免不必要的动态内存分配与拷贝；若派生项目存在硬实时（如 1kHz）控制环，需在该路径明确标注无锁与零堆分配要求。
   - 修改 `std::mutex` / 并发状态访问后，必须运行 `make tsan`。

## 模块级验证

- 单元测试：`make test`（用例在 `tests/test_core.cpp`）
- 内存/并发检测：`make asan`、`make tsan`
- 性能基准（改动热路径时）：`make bench`（基准在 `benchmarks/bench_engine.cpp`）

## 已知易错点与历史记录

> 团队在后续开发中每踩到一个 `core` 模块特有的坑，在此追加 1 条精炼说明（写清 **现象 + WHY + 避坑做法**），并在可能时同步补回归单测。
