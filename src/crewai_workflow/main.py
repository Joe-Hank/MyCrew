#!/usr/bin/env python
"""
CrewAI Workflow — 入口模块 (Unity Game Dev: Not Guilty)
======================================================

启动时自动初始化：
  1. PermissionManager — 路径白名单 + 操作分级 + 审计日志
  2. MCPManager — 动态 MCP 注册/调用管控
  3. 环境检查 — API Key、输出目录

运行后，所有 Agent 的文件操作都受权限控制：
  - 仅允许操作 D:\\UnityProjects\\Not Guilty
  - 普通读写自动放行
  - 删除文件、修改 .unity/.prefab/ProjectSettings 等高危操作需用户确认
  - 所有操作记录到 output/logs/permission_audit.log
"""

import os
import sys
from pathlib import Path

from dotenv import load_dotenv
load_dotenv()

from crewai_workflow.crew import CrewaiWorkflow
from crewai_workflow.permissions import OpType, PermissionManager, PermissionPolicy
from crewai_workflow.mcp_manager import MCPManager, MCPServerConfig

# ── 配置常量 ──────────────────────────────────────────────
UNITY_PROJECT_ROOT = r"D:\UnityProjects\Not Guilty"
DEFAULT_TOPIC = "AI Agents in 2025"


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#  权限与安全初始化
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

def _init_permissions() -> PermissionManager:
    """初始化项目级权限策略。"""
    policy = PermissionPolicy(
        allowed_roots=[UNITY_PROJECT_ROOT],
        allowed_ops=[OpType.READ, OpType.CREATE, OpType.MODIFY, OpType.DELETE],
        require_confirm_on_delete=True,
        require_confirm_on_high_risk=True,
        max_files_per_batch=20,
    )
    pm = PermissionManager.init(policy)
    print(f"🔒 Permission control active")
    print(f"   Allowed root : {UNITY_PROJECT_ROOT}")
    print(f"   Allowed ops  : {[op.value for op in policy.allowed_ops]}")
    print(f"   High-risk confirm : ON")
    print(f"   Audit log    : output/logs/permission_audit.log")
    return pm


def _init_mcp() -> MCPManager:
    """初始化 MCP 管理器（新增 MCP 需用户审批）。"""
    mm = MCPManager.init(require_approval=True)
    print(f"🔌 MCP Manager active (new server registration requires approval)")
    print(f"   MCP audit log : output/logs/mcp_audit.log")
    return mm


def _register_default_mcps(mm: MCPManager):
    """注册默认可用的 MCP Server（auto_approve 跳过确认）。"""
    defaults = [
        MCPServerConfig(
            name="filesystem",
            command="npx",
            args=["-y", "@anthropic/mcp-filesystem"],
            description="File system access for Unity project",
            auto_approve=True,
        ),
    ]
    for cfg in defaults:
        mm.register(cfg)


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#  环境检查
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

def _check_llm_api_key() -> None:
    openai_key = os.getenv("OPENAI_API_KEY")
    anthropic_key = os.getenv("ANTHROPIC_API_KEY")
    ollama_base = os.getenv("OPENAI_API_BASE")
    if not (openai_key or anthropic_key or ollama_base):
        raise EnvironmentError(
            "\n❌ 未找到 LLM API Key 配置！\n"
            "请在 .env 文件中配置 OPENAI_API_KEY / ANTHROPIC_API_KEY / OPENAI_API_BASE"
        )


def _ensure_output_dir() -> None:
    Path("output").mkdir(exist_ok=True)
    Path("output/logs").mkdir(exist_ok=True)


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#  启动入口
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

def _bootstrap():
    """统一初始化：环境检查 → 权限控制 → MCP 管理器。"""
    _check_llm_api_key()
    _ensure_output_dir()
    pm = _init_permissions()
    mm = _init_mcp()
    _register_default_mcps(mm)
    print(f"{'─'*50}")
    return pm, mm


def run():
    """正常运行 Crew 工作流。"""
    pm, _ = _bootstrap()
    inputs = {"topic": DEFAULT_TOPIC}
    print(f"🚀 Starting CrewAI workflow: topic = '{DEFAULT_TOPIC}'")
    print(f"{'─'*50}\n")
    CrewaiWorkflow().crew().kickoff(inputs=inputs)
    # 运行结束后输出审计摘要
    summary = pm.get_audit_summary()
    print(f"\n{'─'*50}")
    print(f"📊 Audit Summary: {summary}")


def train():
    """训练模式。"""
    _bootstrap()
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
    """重放模式。"""
    _bootstrap()  # init permissions + MCP
    try:
        task_id = input("请输入要重放的 task_id: ")
        CrewaiWorkflow().crew().replay(task_id=task_id)
    except Exception as e:
        raise Exception(f"重放失败: {e}") from e


def test():
    """测试模式。"""
    _bootstrap()
    inputs = {"topic": DEFAULT_TOPIC}
    try:
        n = int(input("请输入测试迭代次数: "))
        model_name = os.getenv("OPENAI_MODEL_NAME", "qwen-plus")
        CrewaiWorkflow().crew().test(
            n_iterations=n,
            openai_model_name=model_name,
            inputs=inputs,
        )
    except Exception as e:
        raise Exception(f"测试失败: {e}") from e


if __name__ == "__main__":
    run()
