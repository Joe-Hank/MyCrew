#!/usr/bin/env python
"""
CrewAI Workflow — 入口模块
========================

本文件是整个 CrewAI 工作流的启动入口，提供四个标准接口：
  - run()    : 正常执行工作流（最常用）
  - train()  : 用多轮迭代训练 Crew，生成训练数据
  - replay() : 从某个 Task 节点开始重放执行过程
  - test()   : 测试执行并评估 Crew 的输出质量

使用方式：
  1. crewai run                （通过 CrewAI CLI）
  2. python main.py            （直接运行本文件）
  3. run_crew                  （通过 pyproject.toml 注册的脚本命令）
"""

# ── 环境变量加载 ─────────────────────────────────────────────
# 必须在导入 CrewAI 之前加载 .env，否则 API Key 不会生效
from dotenv import load_dotenv
load_dotenv()

# ── 导入 Crew 定义 ──────────────────────────────────────────
from crewai_workflow.crew import CrewaiWorkflow

# ── 默认调研主题（可自行修改） ──────────────────────────────
DEFAULT_TOPIC = "AI Agents in 2025"


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#  核心接口
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

def run():
    """
    正常运行 Crew 工作流。

    执行流程：
      1. 实例化 CrewaiWorkflow
      2. 调用 .crew() 获取组装好的 Crew 对象
      3. kickoff() 启动执行，传入 {topic} 变量
      4. 结果自动写入 output/report.md
    """
    inputs = {"topic": DEFAULT_TOPIC}
    CrewaiWorkflow().crew().kickoff(inputs=inputs)


def train():
    """
    训练模式 — 多轮迭代执行，用于优化 Agent 表现。

    训练数据保存到 output/training_data.pkl，
    后续可用于分析和改进 Agent 的 prompt。
    """
    inputs = {"topic": DEFAULT_TOPIC}
    try:
        n = int(input("请输入训练迭代次数: "))
        CrewaiWorkflow().crew().train(
            n_iterations=n,
            filename="output/training_data.pkl",
            inputs=inputs,
        )
    except Exception as e:
        raise Exception(f"训练失败: {e}") from e


def replay():
    """
    重放模式 — 从指定的 Task ID 开始重新执行。

    适用场景：某个 Task 失败后，不想从头跑，
    可以指定该 Task 的 ID 从断点继续。
    """
    try:
        task_id = input("请输入要重放的 task_id: ")
        CrewaiWorkflow().crew().replay(task_id=task_id)
    except Exception as e:
        raise Exception(f"重放失败: {e}") from e


def test():
    """
    测试模式 — 执行工作流并用 LLM 评估输出质量。

    使用 openai_model_name 指定的模型作为评估者，
    对 Crew 的输出进行打分和反馈。
    """
    inputs = {"topic": DEFAULT_TOPIC}
    try:
        n = int(input("请输入测试迭代次数: "))
        CrewaiWorkflow().crew().test(
            n_iterations=n,
            openai_model_name="gpt-4o-mini",  # 用于评估的模型
            inputs=inputs,
        )
    except Exception as e:
        raise Exception(f"测试失败: {e}") from e


# ── 直接运行入口 ────────────────────────────────────────────
if __name__ == "__main__":
    run()
