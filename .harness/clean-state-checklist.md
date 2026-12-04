# Clean-State Checklist（任务结束与提交前清洁门禁）

> 适用于单 Agent 会话收尾，以及主 Agent 合并多个 Sub-agent 产出前的统一把关。**任一必选项未通过时，严禁宣告完成或执行 `git commit`。**

## 1. 基线与全量门禁通过

- [ ] `make check` 全绿通过（依次覆盖 `check-format`、`arch-check`、`build`、`test`、`doxygen`、`tidy`、`iwyu`）；
- [ ] 若改动涉及内存管理、原始指针、容器生命周期或 `client` PImpl 资源释放：已额外跑通 `make asan`；
- [ ] 若改动涉及多线程、`std::mutex`、`std::atomic` 或异步状态机：已额外跑通 `make tsan`；
- [ ] 若改动涉及核心计算热路径：已跑 `make bench` 确认无明显性能回退。

## 2. 验证真实性（防“假通过”）

- [ ] 新增行为与边界异常均补充了对应单元测试（`tests/`）；
- [ ] 未通过注释失败用例、放大 `EXPECT_NEAR` / 浮点容差、拉长 timeout 或无理由加 `NOLINT` 来“糊弄过检”。

## 3. 工作区与运行态清洁（防破窗效应）

- [ ] 清理所有临时调试输出（如临时添加的 `std::cout` / `printf`）与死代码注释；
- [ ] 源码树中无残留的构建产物、core dump 或临时测试文件（未发生源码内 `cmake .` 污染）；
- [ ] 临时协作状态黑板 `.harness/workpad.md`（若使用）未被 `git add` 暂存；
- [ ] 若启动过后台 mock/测试进程，已全部清理退出。

## 4. 契约、文档与提交规范同步

- [ ] `include/my_project/` 下新增或修改的公共 API 均已补齐 Doxygen 注释；
- [ ] 若改动了模块边界约束、架构权衡或新踩出模块级易错点，已在同一 Commit 内更新对应 `src/<module>/AGENTS.md` 或 `docs/DECISIONS.md`；
- [ ] `git status` 仅包含本次原子任务预期范围内的文件变更，Commit Message 符合 `.gitlint` 规范且写清 **WHY**。
