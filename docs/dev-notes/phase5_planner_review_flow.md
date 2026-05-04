# Phase 5 — Planner Review 流程修复 (完成)

## 问题描述

执行 504Test 指令时，Planner 完成任务拆解后，后端进入 REVIEW 状态等待用户确认，但前端无任何状态变更和可交互按钮，用户无法操作。

## 根因分析

### Bug 1: 事件名不匹配
- 后端 `harness_svc.py` 的 `patched_transition` 发布事件名为 `project.state`
- 前端 `useWebSocket.ts` 的 `handleProjectEvent` 只处理 `project.state_changed`
- 结果：前端永远收不到状态更新，`activeProject.state` 不会变为 "REVIEW"

### Bug 2: PRD 数据未推送
- `patched_transition` 只发布 `{project_id, state}` — 不含 PRD 数据
- 前端 `TaskPage.tsx` 的 review 视图条件为 `step === "review" && dagLayout`
- `dagLayout` 从未被填充（没有任何机制将 PRD 转为 DAGLayout 并推送）
- 结果：即使状态正确切换到 review，DAG 视图也不会渲染

### Bug 3: 缺少交互按钮
- 原 `PlannerDAG` 组件只有"批准执行"和"重新生成"
- 缺少"取消"按钮和"与 Planner 对话"入口

## 修复内容

### Backend 改动

| 文件 | 改动 |
|------|------|
| `services/harness_svc.py` | `patched_transition` 在 REVIEW 状态额外发布 `project.prd_ready` 事件 |
| `services/harness_svc.py` | 新增 `_prd_to_dag_layout()` 静态方法：PRD → DAGLayout 转换（拓扑排序计算层级） |
| `services/harness_svc.py` | 新增 `get_prd()` 方法：前端重连时恢复 PRD 数据 |
| `services/harness_svc.py` | 新增 `cancel_project()` 方法：发送 'q' 取消项目 |
| `services/harness_svc.py` | 新增 `planner_chat()` 方法：串行发送 'r' + feedback 实现与 Planner 对话 |
| `api/project.py` | 新增 `GET /api/project/{id}/prd` — 获取 PRD 数据 |
| `api/project.py` | 新增 `POST /api/project/{id}/cancel` — 取消项目 |
| `api/project.py` | 新增 `POST /api/project/{id}/planner-chat` — 与 Planner 对话 |

### Frontend 改动

| 文件 | 改动 |
|------|------|
| `types/events.ts` | 新增 `project.state` 和 `project.prd_ready` 事件类型 |
| `types/project.ts` | `DAGNode` 新增 `description`, `deliverables`, `constraints` 可选字段 |
| `hooks/useWebSocket.ts` | `handleProjectEvent` 处理 `project.state` 和 `project.prd_ready` |
| `stores/useProjectStore.ts` | `updateProject` 支持自动添加不存在的项目（刚创建时 store 中可能没有） |
| `stores/useTaskStore.ts` | `setDAGLayout` 支持 `null`（取消时清除） |
| `pages/TaskPage.tsx` | review 步骤：dagLayout 为 null 时显示加载状态；集成 PlannerChatPanel；新增 handleCancel |
| `components/task/PlannerDAG.tsx` | 新增取消按钮、与 Planner 对话按钮、任务详情展开（description/deliverables/constraints） |
| `components/task/PlannerChatPanel.tsx` | **新建** — 与 Planner 直接对话的聊天窗口 |

## 数据流

```
Harness._handle_planning()
  → Planner.generate_prd()
  → harness._prd = result.prd
  → _transition(REVIEW)
    → patched_transition()
      → publish("project.state", {state: "REVIEW"})        ← 状态更新
      → publish("project.prd_ready", {prd, dag_layout})    ← PRD 数据
    → _handle_review()
      → input("请选择:")                                     ← 被 patched_input 拦截
        → publish("task.user_input_required", {prompt})     ← 通知前端
        → wait(input_ready)                                 ← 等待前端回复

前端收到 project.state → useProjectStore.updateProject → TaskPage useEffect → setStep("review")
前端收到 project.prd_ready → useTaskStore.setDAGLayout → TaskPage 渲染 PlannerDAG

用户点击"批准执行" → POST /confirm → ctx.pending_input_response = "c" → input_ready.set()
用户点击"取消"     → POST /cancel  → ctx.pending_input_response = "q" → input_ready.set()
用户发送反馈       → POST /planner-chat → 'r' + sleep + feedback → Planner 重新生成
```

## 已知限制

1. **planner_chat 的时序依赖**: `planner_chat()` 用 `await asyncio.sleep(0.5)` 等待第一个 input 被消费后再发送反馈。这是临时方案，理想做法是重构 Harness 的 REVIEW 交互为单次结构化输入。

2. **PRD 重新生成后的 DAG 更新**: Planner 重新生成 PRD 后，Harness 会再次进入 REVIEW 状态，`patched_transition` 会再次发布 `project.prd_ready`，前端会自动更新 DAG。但中间有一段 PLANNING 状态的等待期，前端需要处理这个过渡。

## 待办

- [ ] 重构 Harness REVIEW 交互为单次结构化输入（消除 sleep 时序依赖）
- [ ] PRD 重新生成时前端显示 loading 过渡状态
- [ ] 支持在 DAG 视图中拖拽调整任务顺序
- [ ] 支持在 DAG 视图中直接编辑任务描述（不仅是标题）
