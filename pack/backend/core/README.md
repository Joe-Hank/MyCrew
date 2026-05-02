# core/ — crewai_workflow 引用说明

## 设计原则

**不复制代码**。本目录不包含任何 `crewai_workflow` 源文件。

后端通过 `sys.path` 注入方式直接引用现有的 `crewai_workflow` 包：

```python
# main.py 启动时注入
import sys
sys.path.insert(0, r"d:\ClaudeData\Claude-CrewAIWorkflow\src")

# 之后可直接 import
from crewai_workflow.harness import run_harness
from crewai_workflow.planner import Planner
from crewai_workflow.mcp_config import MCP_SERVERS
```

## 为什么不复制

1. **单一真相源**：避免两份代码不同步
2. **持续演进**：`crewai_workflow` 仍在迭代，复制会导致分叉
3. **打包时处理**：PyInstaller 打包时通过 `--paths` 或 `hiddenimports` 解决

## 引用路径

- 源码位置：`d:\ClaudeData\Claude-CrewAIWorkflow\src\crewai_workflow\`
- 配置目录：`d:\ClaudeData\Claude-CrewAIWorkflow\src\crewai_workflow\config\`
- 输出目录：`d:\ClaudeData\MyCrew\output\`

## 需要引用的模块

| 模块 | 用途 | 引用方 |
|------|------|--------|
| `harness.py` | 项目运行主循环 | `harness_svc.py` |
| `planner.py` | PRD 生成 + 任务分解 | `harness_svc.py` |
| `crews/factory.py` | Crew 实例化 | `harness_svc.py` |
| `crews/registry.py` | Crew 注册表 | `agent_svc.py` |
| `mcp_config.py` | MCP 配置 | `mcp_svc.py`, `config_svc.py` |
| `path_config.py` | 路径配置 | `config_svc.py`, `doc_svc.py` |
| `config/agents/*.yaml` | Agent 定义 | `agent_svc.py` |
| `config/project_paths.yaml` | 项目路径 | `config_svc.py` |
