#!/usr/bin/env python
"""CrewAI Workflow — 入口模块。"""

from dotenv import load_dotenv

load_dotenv()

from crewai_workflow.crew import CrewaiWorkflow


def run():
    """正常运行 crew。"""
    inputs = {"topic": "AI Agents in 2025"}
    CrewaiWorkflow().crew().kickoff(inputs=inputs)


def train():
    """训练 crew（指定迭代次数）。"""
    inputs = {"topic": "AI Agents in 2025"}
    try:
        CrewaiWorkflow().crew().train(
            n_iterations=int(input("How many iterations? ")),
            filename="output/training_data.pkl",
            inputs=inputs,
        )
    except Exception as e:
        raise Exception(f"Training failed: {e}") from e


def replay():
    """从指定 task 重放 crew 执行。"""
    try:
        CrewaiWorkflow().crew().replay(
            task_id=input("Enter task_id to replay from: ")
        )
    except Exception as e:
        raise Exception(f"Replay failed: {e}") from e


def test():
    """测试 crew 执行并返回评估结果。"""
    inputs = {"topic": "AI Agents in 2025"}
    try:
        CrewaiWorkflow().crew().test(
            n_iterations=int(input("How many iterations? ")),
            openai_model_name="gpt-4o-mini",
            inputs=inputs,
        )
    except Exception as e:
        raise Exception(f"Test failed: {e}") from e


if __name__ == "__main__":
    run()
