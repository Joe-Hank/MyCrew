# Phase 4 — 扩展功能模块 (完成)

## 完成内容

### Backend Services (6 个)
| 服务 | 文件 | 职责 |
|------|------|------|
| HardwareService | `services/hardware_svc.py` | 5s 轮询 CPU/RAM/GPU/VRAM，通过 EventBus 推送 `hw:stats` |
| ConfigService | `services/config_svc.py` | 读写 YAML 配置文件 (agents/tasks/llm/paths/app) |
| DocumentService | `services/doc_svc.py` | 扫描 output/docs 目录树，按分类过滤，读取文件内容 |
| AgentService | `services/agent_svc.py` | 解析 agents.yaml/tasks.yaml，检查 Agent 可用性，管理技能积累 |
| MCPService | `services/mcp_svc.py` | 读取 .mcp.json，心跳检测，单个/全部重连 |
| AIService | `services/ai_svc.py` | 多模型 AI 对话，会话管理，流式响应通过 EventBus |

### Backend API (6 个)
| 路由 | 文件 | 端点 |
|------|------|------|
| hardware | `api/hardware.py` | GET /api/hardware |
| config | `api/config.py` | GET/PUT /api/config/{category} |
| document | `api/document.py` | GET /api/documents, GET /api/documents/content |
| agent | `api/agent.py` | GET /api/agents, GET /api/crews, POST /api/agents/{name}/skills |
| mcp | `api/mcp.py` | GET /api/mcp, POST /api/mcp/{name}/reconnect, POST /api/mcp/reconnect-all |
| chat | `api/chat.py` | POST /api/chat/send, GET /api/chat/sessions, DELETE /api/chat/sessions/{id} |

### main.py 更新
- lifespan 中初始化全部 9 个服务 + DI 注入
- 注册全部 9 个路由 (project/task/ws + 6 个新增)
- app.state 保存所有服务实例

### Frontend Pages (3 个实现)
| 页面 | 文件 | 功能 |
|------|------|------|
| EmployeePage | `pages/EmployeePage.tsx` | Agents/Crews 标签切换，卡片网格，技能积累展开 |
| DocumentPage | `pages/DocumentPage.tsx` | 分类标签 + 搜索，左侧文件树，右侧文件预览 |
| SettingsPage | `pages/SettingsPage.tsx` | MCP 连接管理面板 + LLM/路径/应用配置编辑器 |

### models/schemas.py
已包含所有 DTO: ApiResponse, ConfigUpdateRequest, MCPStatusResponse, HardwareStats, AISendRequest 等

## 架构决策
- 所有服务通过 main.py lifespan 统一初始化，依赖注入到 API 模块
- MCP 状态使用 Record<string, MCPConnection> 存储，支持按名称快速查找
- 配置编辑使用 textarea + JSON/YAML 文本模式，后续可升级为 Monaco Editor
- 文档浏览使用递归树组件 + 前端搜索过滤

## 待办 (Phase 5+)
- [ ] VersionPage / UserPage 实现
- [ ] 前端 `pnpm install` 安装依赖
- [ ] WebSocket 事件驱动实时更新 (hw:stats → HardwareStore)
- [ ] Monaco Editor 替换 textarea
- [ ] Agent 配置可视化表单 + YAML 双模式
- [ ] Crew 拖拽编辑
- [ ] 端到端集成测试
