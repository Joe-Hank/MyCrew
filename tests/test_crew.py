"""
CrewAI Workflow 基础测试
=======================

验证 Crew 构建、Agent 配置、MCP 分配是否正确。

运行：
  pip install -e .
  pytest tests/
"""

import pytest


def test_legacy_crew_creation():
    """向后兼容：CrewaiWorkflow 能正确实例化 14 Agent + 14 Task"""
    from crewai_workflow.crew import CrewaiWorkflow

    workflow = CrewaiWorkflow()
    crew_instance = workflow.crew()

    assert crew_instance is not None
    assert len(crew_instance.agents) == 14, f"Expected 14 agents, got {len(crew_instance.agents)}"
    assert len(crew_instance.tasks) == 14, f"Expected 14 tasks, got {len(crew_instance.tasks)}"


def test_planning_crew():
    from crewai_workflow.crews import build_planning_crew

    crew = build_planning_crew()
    assert len(crew.agents) == 1
    assert crew.agents[0].role == "Project Manager"
    assert len(crew.tasks) == 2


def test_design_crew():
    from crewai_workflow.crews import build_design_crew

    crew = build_design_crew()
    assert len(crew.agents) == 3
    roles = {a.role for a in crew.agents}
    assert "System Designer" in roles
    assert "Level Designer" in roles
    assert "Narrative Designer" in roles


def test_art_crew():
    from crewai_workflow.crews import build_art_crew

    crew = build_art_crew()
    assert len(crew.agents) == 6
    assert len(crew.tasks) == 6


def test_tech_crew():
    from crewai_workflow.crews import build_tech_crew

    crew = build_tech_crew()
    assert len(crew.agents) == 2
    roles = {a.role for a in crew.agents}
    assert "Technical Artist" in roles or "Technical Artist (TA)" in roles
    assert "Unity Developer" in roles


def test_audio_crew():
    from crewai_workflow.crews import build_audio_crew

    crew = build_audio_crew()
    assert len(crew.agents) == 1
    assert len(crew.tasks) == 1


def test_qa_crew():
    from crewai_workflow.crews import build_qa_crew

    crew = build_qa_crew()
    assert len(crew.agents) == 2
    assert len(crew.tasks) == 2


def test_mcp_assignment():
    """验证 MCP 分配逻辑正常（不依赖 env 中的 API Key）"""
    from crewai_workflow.mcp_config import get_agent_mcps

    ta_mcps = get_agent_mcps("technical_artist")
    assert len(ta_mcps) >= 2, "TA should have at least Unity + Blender MCPs"

    modeler_mcps = get_agent_mcps("modeler_3d")
    assert len(modeler_mcps) >= 2, "3D Modeler should have Blender + Unity MCPs"


def test_flow_import():
    """验证 Flow 可正常导入"""
    from crewai_workflow.flow import GameDevFlow, GameDevState

    state = GameDevState(task_file="ALL", complexity="simple")
    assert state.complexity == "simple"
