# Claude-CrewAIWorkflow

| 字段 | 内容 |
|------|------|
| 项目ID | 20260422-001 |
| 中文别名 | Unity 游戏开发多智能体工作流 |
| 创建日期 | 2026-04-22 |
| 最后修改 | 2026-04-24 |
| 当前版本 | 0.2.0 |
| 开发语言 | Python 3 |
| 依赖环境 | Python 3.10+, crewai[tools]>=1.14.2, python-dotenv |
| 入口文件 | src/crewai_workflow/main.py |
| 运行命令 | `python -m crewai_workflow.main` |
| 项目状态 | 生产就绪 |

## 功能简介

基于 CrewAI 的 Unity 游戏开发多 Agent 工作流系统。

- **14 个专业 Agent**：覆盖项目管理、策划、技术、美术、音频、QA 全管线
- **6 个 Crew**：Planning / Design / Art / Tech / Audio / QA，按开发阶段分组
- **2 种 Flow**：Simple (indie/prototype) 和 Complex (full production)，PM 交互式选择
- **8 个 MCP 集成**：Unity, Blender, ComfyUI, Figma, Notion, GitHub, Tavily, Filesystem
- **权限控制**：文件操作白名单 + 高危操作确认 + 审计日志
- YAML 驱动配置，与代码解耦

## 标签
`#AI` `#多智能体` `#CrewAI` `#Unity` `#游戏开发` `#工作流`

## 引用素材
无

## 版本日志
- 0.2.0 - 2026-04-24 完整重构：14 Agent + 6 Crew + 2 Flow + 8 MCP
- 0.1.0 - 2026-04-22 初始脚手架

## 备注
使用 CrewAI Flow API 编排多 Crew 协作，支持 Qwen / OpenAI / Anthropic / Ollama 等 LLM 后端。
