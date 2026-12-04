# `src/client` 模块规范与避坑说明

- **模块职责**：`my_project::client` 对外客户端 / SDK 封装层，向上游业务或 ROS 2 Wrapper 提供稳定、低耦合的调用契约。
- **对应公共头**：`include/my_project/client/client.hpp`。
- **私有实现头**：`src/client/client_impl.hpp`（对外不可见）。

## 模块硬约束

1. **严格守住 PImpl 封装边界**：
   - `include/my_project/client/` 下的公共头文件严禁 `#include` 任何私有头文件（`*_impl.hpp`）或第三方通信/序列化库头文件（如 DDS、ZeroMQ、Protobuf）；所有内部状态与三方依赖必须收敛在 `src/client/client_impl.hpp` 与 `.cpp` 中。
   - `Client` 的析构函数、移动构造/赋值函数定义必须留在 `client.cpp` 中（确保 `std::unique_ptr<Impl>` 销毁时 `Impl` 为完整类型）。
2. **公共 API 注释强门禁**：`include/my_project/client/` 下新增或修改的任何公开类、结构体、字段、方法与参数必须同步补全 Doxygen 注释，否则 `make doxygen` 将直接阻断。
3. **生命周期与线程安全**：
   - 修改 `connect()` / `disconnect()` / 异步回调或原子状态（`std::atomic` 内存序）后，必须运行 `make tsan` 与 `make asan`；
   - 析构路径必须保证安全停止后台线程/回调，禁止出现悬空 `this`。

## 模块级验证

- 公共 API 注释门禁：`make doxygen`
- 示例与集成视角验证：`make build` 后可运行 `build/debug/examples/basic_client`
- 单测与并发校验：`make test`、`make asan`、`make tsan`

## 已知易错点与历史记录

> 团队在后续接入真实通信传输或异步重连逻辑时，将 `client` 模块特有的协议/超时/断连坑点沉淀在此。
