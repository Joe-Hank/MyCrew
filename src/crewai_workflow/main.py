#!/usr/bin/env python
"""
CrewAI Workflow — 入口模块
=========================

启动 GameDevFlow：
  1. PM 询问用户要执行哪个任务配置
  2. PM 评估项目复杂度
  3. 根据复杂度执行 Simple / Complex 工作流

权限控制和 MCP 管理在启动时自动初始化。
"""

import os
import sys
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

from crewai_workflow.permissions import OpType, PermissionManager, PermissionPolicy

UNITY_PROJECT_ROOT = r"D:\UnityProjects\Not Guilty"


# ── 初始化 ───────────────────────────────────────────────────

def _init_permissions() -> PermissionManager:
    policy = PermissionPolicy(
        allowed_roots=[UNITY_PROJECT_ROOT],
        allowed_ops=[OpType.READ, OpType.CREATE, OpType.MODIFY, OpType.DELETE],
        require_confirm_on_delete=True,
        require_confirm_on_high_risk=True,
        max_files_per_batch=20,
    )
    pm = PermissionManager.init(policy)
    print(f"[Permission] Active | Root: {UNITY_PROJECT_ROOT}")
    return pm


def _check_llm_api_key() -> None:
    if not (
        os.getenv("OPENAI_API_KEY")
        or os.getenv("ANTHROPIC_API_KEY")
        or os.getenv("OPENAI_API_BASE")
    ):
        raise EnvironmentError(
            "\nNo LLM API Key found.\n"
            "Set OPENAI_API_KEY / ANTHROPIC_API_KEY / OPENAI_API_BASE in .env"
        )


def _bootstrap():
    _check_llm_api_key()
    Path("output").mkdir(exist_ok=True)
    Path("output/logs").mkdir(exist_ok=True)
    pm = _init_permissions()
    print("-" * 50)
    return pm


# ── 主入口 ───────────────────────────────────────────────────

def run():
    """启动 GameDevFlow 交互式工作流"""
    pm = _bootstrap()

    from crewai_workflow.flow import GameDevFlow

    print("\nStarting Unity Game Dev Workflow...\n")
    flow = GameDevFlow()
    result = flow.kickoff()

    summary = pm.get_audit_summary()
    print(f"\n{'=' * 50}")
    print(f"Workflow complete.")
    print(f"Audit: {summary}")
    return result


def run_simple():
    """直接运行 Simple Flow（跳过交互询问）"""
    pm = _bootstrap()

    from crewai_workflow.flow import GameDevFlow, GameDevState

    flow = GameDevFlow()
    flow.state = GameDevState(task_file="ALL", complexity="simple")
    result = flow.kickoff()

    summary = pm.get_audit_summary()
    print(f"\nAudit: {summary}")
    return result


def run_complex():
    """直接运行 Complex Flow（跳过交互询问）"""
    pm = _bootstrap()

    from crewai_workflow.flow import GameDevFlow, GameDevState

    flow = GameDevFlow()
    flow.state = GameDevState(task_file="ALL", complexity="complex")
    result = flow.kickoff()

    summary = pm.get_audit_summary()
    print(f"\nAudit: {summary}")
    return result


def train():
    """训练模式（使用 Planning Crew 做演示）"""
    _bootstrap()
    from crewai_workflow.crews import build_planning_crew

    try:
        n = int(input("Training iterations: "))
        crew = build_planning_crew()
        crew.train(
            n_iterations=n,
            filename="output/training_data.pkl",
            inputs={},
        )
    except Exception as e:
        raise Exception(f"Training failed: {e}") from e


def test():
    """测试模式"""
    _bootstrap()
    from crewai_workflow.crews import build_planning_crew

    try:
        n = int(input("Test iterations: "))
        model_name = os.getenv("OPENAI_MODEL_NAME", "qwen-plus")
        crew = build_planning_crew()
        crew.test(
            n_iterations=n,
            openai_model_name=model_name,
            inputs={},
        )
    except Exception as e:
        raise Exception(f"Test failed: {e}") from e


if __name__ == "__main__":
    run()
