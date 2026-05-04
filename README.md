# Claude-CrewAIWorkflow

CrewAI 多智能体工作流模板 — 研究→总结示例工作流。

## 快速开始

### 1. 安装依赖

```bash
pip install -e .
```

或使用 requirements.txt：

```bash
pip install -r requirements.txt
```

### 2. 配置环境变量

```bash
cp .env.example .env
# 编辑 .env，填入你的 API Key
```

### 3. 运行

```bash
# 方式一：CrewAI CLI
crewai run

# 方式二：Python 脚本
python -c "from crewai_workflow.main import run; run()"

# 方式三：直接运行
python src/crewai_workflow/main.py

# 方式四：可视化工作流流程
python visualize_flow.py
# 或安装后使用: visualize_flow
```

运行结束后，结果将输出到 `output/report.md`。

## 工作流可视化

项目包含了工作流的可视化功能，可以生成流程图显示 Agent 和 Task 的执行顺序：

```bash
# 生成详细的流程图
python visualize_flow.py
```

流程图将保存到 `output/workflow_detailed_flow.png`，显示：
- Researcher → Unity Developer → Writer 的执行顺序
- 每个任务分配给对应代理的关系
- 完整的 Sequential 工作流流程

## 项目结构

```
MyCrew/
├── src/                    # Python 核心库 (CrewAI 工作流引擎)
│   └── crewai_workflow/
│       ├── main.py         # CLI 入口
│       ├── crew.py         # @CrewBase 类
│       ├── config/         # Agent/Task YAML 配置
│       └── tools/          # 自定义工具
├── desktop/                # 桌面应用 (Tauri + React + FastAPI)
│   ├── backend/            #   Python FastAPI 后端
│   ├── frontend/           #   React + Vite 前端
│   └── src-tauri/          #   Tauri Rust 壳层
├── data/                   # 运行时数据 (config/db/cache/logs)
├── docs/                   # 文档集中管理
├── tests/                  # 测试
├── output/                 # 运行输出
└── assets/                 # 静态资源
```

详细结构说明见 `docs/StructureDescription.md`。

## 自定义

### 修改主题

编辑 `main.py` 中的 `inputs` 字典：

```python
inputs = {"topic": "你的调研主题"}
```

### 添加新 Agent / Task

1. 在 `config/agents.yaml` 添加 Agent 配置
2. 在 `config/tasks.yaml` 添加 Task 配置
3. 在 `crew.py` 添加对应的 `@agent` 和 `@task` 方法

### 切换执行模式

在 `crew.py` 的 `crew()` 方法中，将 `process=Process.sequential` 改为 `process=Process.hierarchical`。

## LLM 配置

支持三种 LLM 后端，在 `.env` 中配置：

- **OpenAI**（默认）：设置 `OPENAI_API_KEY`
- **Qwen 3.6**（OpenAI 兼容接口）：设置 `OPENAI_API_BASE` 和 `OPENAI_MODEL_NAME=qwen-3.6`
- **Anthropic**：设置 `ANTHROPIC_API_KEY`
- **本地模型**（Ollama）：设置 `OPENAI_API_BASE=http://localhost:11434/v1`
