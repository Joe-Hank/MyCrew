"""CrewAI Workflow 基础测试。"""

import pytest


def test_crew_creation():
    """验证 Crew 能正确实例化。"""
    from crewai_workflow.crew import CrewaiWorkflow

    workflow = CrewaiWorkflow()
    crew_instance = workflow.crew()
    assert crew_instance is not None
    assert len(crew_instance.agents) == 2
    assert len(crew_instance.tasks) == 2


def test_agents_config():
    """验证 Agent 配置正确加载。"""
    from crewai_workflow.crew import CrewaiWorkflow

    workflow = CrewaiWorkflow()
    researcher = workflow.researcher()
    writer = workflow.writer()
    assert "Research" in researcher.role
    assert "Writer" in writer.role


def test_web_search_tool():
    """验证自定义工具可实例化并返回结果。"""
    from crewai_workflow.tools.web_search_tool import WebSearchTool

    tool = WebSearchTool()
    result = tool._run(query="test query")
    assert "test query" in result
    assert "Stub" in result
