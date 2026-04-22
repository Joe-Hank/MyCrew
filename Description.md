# Claude-CrewAIWorkflow

| 字段 | 内容 |
|------|------|
| 项目ID | 20260422-001 |
| 中文别名 | CrewAI多智能体工作流模板 |
| 创建日期 | 2026-04-22 |
| 最后修改 | 2026-04-22 |
| 当前版本 | 0.1.0 |
| 开发语言 | Python 3 |
| 依赖环境 | Python 3.10+, crewai[tools]>=1.14.2, python-dotenv |
| 入口文件 | src/crewai_workflow/main.py |
| 运行命令 | `crewai run` 或 `python -c "from crewai_workflow.main import run; run()"` |
| 项目状态 | 开发中 |

## 功能简介

CrewAI 多 Agent 协作工作流基础模板，可作为后续更多 AI Agent 项目的起点。
- 内置 **研究→总结** 示例工作流（Researcher + Writer 双 Agent）
- 支持顺序执行（Sequential）和层级执行（Hierarchical）两种流程模式
- YAML 驱动的 Agent/Task 配置，与代码解耦
- 自定义工具示例（WebSearchTool），可扩展接入真实搜索 API
- 支持 `{topic}` 变量插值，灵活指定调研主题
- 兼容 OpenAI / Anthropic / 本地模型（Ollama）三种 LLM 后端

## 标签
`#AI` `#多智能体` `#CrewAI` `#工作流` `#模板`

## 引用素材
无

## 已知问题 / TODO
- [ ] WebSearchTool 为 stub 实现，需接入真实搜索 API 后方可使用
- [ ] 需在 `.env` 中配置 LLM API Key 后才能运行

## 版本日志
- 0.1.0 - 2026-04-22 初始脚手架

## 备注
基于 CrewAI 框架最佳实践搭建，`src/crewai_workflow/` 嵌套结构同时满足程序广场规范和 CrewAI `@CrewBase` 自动发现机制。
