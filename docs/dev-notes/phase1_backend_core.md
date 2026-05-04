# Phase 1 记忆压缩 — 后端核心实现

## 完成状态: ✅ 全部完成

## 架构概览

```
pack/backend/
├── main.py                  # FastAPI 入口, lifespan 初始化, 路由注册
├── event_bus.py             # 异步事件总线 (publish/subscribe, 支持 "*" 通配)
├── interaction.py           # WebInteraction — input() 桥接到前端
├── db.py                    # aiosqlite 数据库 (project_runs + logs 表)
├── models/
│   ├── schemas.py           # Pydantic 模型 (ApiResponse, StartProjectRequest, etc.)
│   └── db_models.py         # DB 建表 SQL
├── services/
│   ├── harness_svc.py       # 核心: 包装 Harness, 线程运行 + input 猴补丁
│   ├── task_svc.py          # DAG 构建 + 任务状态跟踪
│   └── log_svc.py           # 结构化日志 → SQLite + EventBus
└── api/
    ├── ws.py                # WebSocket Hub — 订阅 EventBus 广播到前端
    ├── project.py           # REST: start/confirm/pause/respond/list
    └── task.py              # REST: tasks/dag/progress/respond/chat/logs
```

## 关键设计决策

### 1. Harness 桥接策略 (harness_svc.py)
- **不修改 crewai_workflow 源码**
- `Harness.run()` 在 `asyncio.to_thread()` 中运行
- `builtins.input` 全局替换, 通过 `threading.current_thread().ident` 区分 Harness 线程
- Harness 线程中的 `input()` → 发布 `task.user_input_required` 事件 → 前端回传 → `threading.Event.wait()` 解除阻塞
- `_log` / `_transition` 方法被猴补丁, 通过 `asyncio.run_coroutine_threadsafe` 发布事件

### 2. 依赖注入模式
- 模块级 `_xxx: Service | None = None` + `init_xxx()` 函数
- `main.py` 的 `lifespan` 中按顺序初始化: EventBus → DB → LogSvc → TaskSvc → HarnessSvc → API init

### 3. 事件流
```
Harness._log()  →  EventBus.publish("log.entry")  →  WS Hub  →  前端
Harness._transition()  →  EventBus.publish("project.state")  →  WS Hub  →  前端
前端 user_response  →  WS Hub  →  interaction.resolve()  →  threading.Event.set()
```

### 4. 数据库
- SQLite via aiosqlite, 文件: `pack/data/mycrew.db`
- 两张表: `project_runs` (项目历史), `logs` (结构化日志)

## API 端点

| 方法 | 路径 | 功能 |
|------|------|------|
| GET | /api/health | 健康检查 |
| GET | /api/state/snapshot | 全量状态快照 (WS 重连) |
| POST | /api/project/start | 启动项目 |
| POST | /api/project/{id}/confirm | 确认 PRD |
| POST | /api/project/{id}/pause | 暂停项目 |
| POST | /api/project/{id}/respond | 回传用户输入 |
| GET | /api/project/{id} | 项目状态 |
| GET | /api/projects | 项目列表 |
| GET | /api/project/{id}/tasks | 任务列表 |
| GET | /api/project/{id}/dag | DAG 布局 |
| GET | /api/project/{id}/progress | 进度统计 |
| POST | /api/task/{id}/respond | 任务交互响应 |
| POST | /api/task/{id}/chat | Agent 对话 |
| GET | /api/logs | 日志查询 |
| WS | /ws | WebSocket 实时推送 |

## WS 消息协议

服务端 → 客户端:
```json
{"type": "project.state", "data": {"project_id": "...", "state": "EXECUTING"}}
{"type": "log.entry", "data": {"level": "INFO", "message": "..."}}
{"type": "task.user_input_required", "data": {"request_id": "...", "prompt": "..."}}
```

客户端 → 服务端:
```json
{"type": "user_response", "data": {"request_id": "...", "response": "c"}}
{"type": "ping", "data": {}}
```

## 下一步: Phase 2

- [ ] 前端 React 骨架 (Vite + React + TypeScript)
- [ ] Tauri 壳 (src-tauri/)
- [ ] WebSocket 客户端 hook
- [ ] DAG 可视化组件
- [ ] 日志面板组件
