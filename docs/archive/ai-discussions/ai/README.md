# 通用 AI 开发 Agent 框架

> **一个 Prompt，完成所有开发。** 零配置，零概念。粘贴 → 说话 → 开始。

---

## 使用方法

1. 在 Trae IDE 中新建会话
2. 粘贴 `.ai/agents/meta/agent.md` 的内容作为第一条消息
3. 说："我想做一个..."

Meta-Agent 会自动：
- 通过对话了解你的项目
- 生成配置文件
- 调用编码Agent写代码
- 调用测试Agent验证质量
- 管理版本和报告

---

## 目录结构

```
.ai/
├── agents/meta/agent.md       ← ★ 唯一入口（粘贴到对话中）
├── agents/coder/agent.md      ← 编码Agent模板
├── agents/coder/memory.md     ← 编码Agent持久记忆
├── agents/tester/agent.md     ← 测试Agent模板
├── agents/tester/memory.md    ← 测试Agent持久记忆
├── rules/00-constitution.mdc  ← 全局红线
├── config.yaml                ← 自动生成的项目配置
├── versions/CURRENT.md        ← 当前版本状态
├── reports/TEST_REPORT.md     ← 最新测试报告
├── specs/active/              ← 活跃功能Spec
└── setup.ps1                  ← 一键配置脚本
```

---

## 工作原理

```
用户 ←→ Meta-Agent（一个Agent，一个会话）
           │
           │ 需求发现: 对话了解项目 → 自动生成 config.yaml
           │
           │ 规划执行: 按规模决定策略（直接改/Task编码/Task测试）
           │
           ├── Task("coder")    ← 编码 + 写 memory.md
           └── Task("tester")   ← 测试 + 写 memory.md
```

### 记忆系统

每个子Agent有自己的 `memory.md`，File Storage 中持久化：

```
第1次 Task: 从空的 memory.md 开始
  → 完成后写 "修改了 auth.py L45-80"

第2次 Task: 读取 memory.md → 知道上次改了什么
  → 不需要重新探索全部代码
  → 完成后追加新记录

超过500字自动瘦身：保留最近3条
```

---

## Token 效率

| 场景 | 策略 | Token消耗 |
|------|------|----------|
| 小改动（<30行） | Meta自己改，不调度 | 最低 |
| 中等改动 | Task(coder) 一次完成 | 中 |
| 大功能 | spec确认 → coder → tester | 高但可控 |
| 连续同类任务 | memory.md 提供上下文 | 递减 |

---

*适用于任何类型的软件开发项目。*
