---
name: review-commit
description: >-
  Run local deterministic gates (make check / asan / tsan), spawn an isolated
  read-only AI code review against .harness/evaluator-rubric.md, stamp the
  staged diff, verify .harness/clean-state-checklist.md, and create a
  gitlint-compliant local commit. Use whenever committing code changes in this
  repository; never run raw git commit directly.
---

# `review-commit` — 本地门禁、独立 AI 评审与规范提交

本技能将「精准暂存 → 确定性机械门禁 → 独立只读 AI 语义评审 → 离线验章 → 规范 `git commit`」固化为本地提交闭环。**本技能只负责本地提交，绝不合并主线、绝不 `git push`。**

## 执行步骤（严格按序推进，遇阻断立即停机）

### Step 1：敏感检查与精准暂存
1. 检查 `git status` 与改动清单，拦截疑似敏感文件（`.env`、`*.pem`、`*.key`、密钥/Token）及未清理临时产物（`core.*`、`.harness/workpad.md`、`build/`）。
2. 按本次任务范围精准 `git add -- <files>`，**严禁无条件执行 `git add -A`**。

### Step 2：确定性机械门禁（必须先于 AI Review）
1. 运行常规全检：`make check`（覆盖 `check-format` → `arch-check` → `build` → `test` → `doxygen` → `tidy` → `iwyu`）。
2. 根据 `git diff --cached` 风险按需加跑：
   - 改动内存管理、原始指针、容器生命周期或 PImpl 资源释放 → `make asan`
   - 改动多线程、`std::mutex`、`std::atomic` 或异步状态机 → `make tsan`
   - 改动核心计算热路径 → `make bench`
3. 任一门禁失败 → **立即修复并重跑本步**，全绿前不得进入 Step 3。

### Step 3：独立只读 AI 语义评审与盖章
1. **强制上下文隔离**：严禁在当前写代码的会话中自评！必须启动一个**全新、严格只读的子代理（Sub-agent）**承担评审角色。
2. 向只读评审子代理提供：
   - 评分量表：`.harness/evaluator-rubric.md`
   - 待提交变更：`git diff --cached` 及必要关联上下文
   - 客观证据：Step 2 各验证命令的真实运行结果摘要
3. 按评审子代理给出的结构化裁决执行：
   - **`Revise` 或 `Block`**：**立即阻断提交**，按 `file:line` 证据清单修复后重新从 Step 1 执行（同一任务自动打回最多 **2 轮**，超限停止并交由人工裁决）。
   - **`Accept`**（总分 ≥ 8 且无 0 分项与 Blocker）：写入本地离线评审指纹章：
     ```bash
     python3 .harness/review-stamp.py --write --verdict Accept --score "<X>/10"
     ```

### Step 4：清洁门禁与规范提交
1. 逐项核对 `.harness/clean-state-checklist.md`；若此时发生任何文件修改，必须回到 Step 1 重跑（暂存区变更会使旧指纹章自动失效）。
2. 按 `.agents/skills/git-commit-style/SKILL.md` 与 `.gitlint` 撰写 Commit Message（确保 `type`/`scope` 准确、正文写清 **WHY**、破坏公共 API/ABI 时标注 `!` 与 `BREAKING CHANGE:`）。
3. 执行 `git commit -m "..."`：
   - **严禁使用 `--no-verify` 或 `SKIP=...`**；
   - `.pre-commit-config.yaml` 会自动二次复核架构守卫、`ai-review-stamp` 指纹章及静态检查；若被拦截，如实汇报并修复。
