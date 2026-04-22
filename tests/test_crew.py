"""
CrewAI Workflow 基础测试
=======================

测试内容：
  1. Crew 能否正确实例化（Agent 数量、Task 数量）
  2. Agent 配置是否从 YAML 正确加载
  3. 自定义工具能否正常调用

运行方式：
  pip install -e .     # 先安装项目（确保包可导入）
  pytest tests/        # 执行测试
"""

import pytest


def test_crew_creation():
    """验证 Crew 能正确实例化，且包含预期数量的 Agent 和 Task。"""
    from crewai_workflow.crew import CrewaiWorkflow

    workflow = CrewaiWorkflow()
    crew_instance = workflow.crew()

    assert crew_instance is not None, "Crew 实例不应为 None"
    assert len(crew_instance.agents) == 2, "应有 2 个 Agent（researcher + writer）"
    assert len(crew_instance.tasks) == 2, "应有 2 个 Task（research + summarize）"


def test_agents_config():
    """验证 Agent 的角色名称从 YAML 正确加载。"""
    from crewai_workflow.crew import CrewaiWorkflow

    workflow = CrewaiWorkflow()

    researcher = workflow.researcher()
    writer = workflow.writer()

    assert "Research" in researcher.role, \
        f"Researcher 角色名应包含 'Research'，实际为: {researcher.role}"
    assert "Writer" in writer.role, \
        f"Writer 角色名应包含 'Writer'，实际为: {writer.role}"


def test_web_search_tool():
    """验证自定义搜索工具能实例化并返回 stub 结果。"""
    from crewai_workflow.tools.web_search_tool import WebSearchTool

    tool = WebSearchTool()
    result = tool._run(query="test query")

    assert "test query" in result, "返回结果应包含查询词"
    assert "Stub" in result, "Stub 实现应在结果中标明"
