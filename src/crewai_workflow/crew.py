"""
CrewAI Workflow — Crew 定义模块 (Unity Game Dev)
================================================

定义了 Unity 游戏开发工作流的 Agent、Task 和 Crew 组装。
文件操作工具内置权限控制，高危操作自动触发用户确认。
"""

from crewai import Agent, Crew, Process, Task
from crewai.project import CrewBase, agent, crew, task

from crewai_workflow.tools.unity_file_tool import (
    UnityFileDeleteTool,
    UnityFileListTool,
    UnityFileReadTool,
    UnityFileWriteTool,
)
from crewai_workflow.tools.web_search_tool import WebSearchTool

UNITY_PROJECT_ROOT = r"D:\UnityProjects\Not Guilty"


@CrewBase
class CrewaiWorkflow:
    """
    Unity 游戏开发多 Agent 工作流 (Not Guilty)。

    流程（Sequential 顺序执行）：
      ┌────────────┐    ┌──────────────────┐    ┌────────────┐
      │ Researcher │ →  │ Unity Developer  │ →  │   Writer   │
      │ 调研设计   │    │ 实现功能         │    │ 撰写文档   │
      └────────────┘    └──────────────────┘    └────────────┘
    """

    # ── Agent 定义 ────────────────────────────────────────

    @agent
    def researcher(self) -> Agent:
        return Agent(
            config=self.agents_config["researcher"],
            tools=[WebSearchTool()],
            verbose=True,
        )

    @agent
    def unity_developer(self) -> Agent:
        file_tools = [
            UnityFileReadTool(project_root=UNITY_PROJECT_ROOT),
            UnityFileWriteTool(project_root=UNITY_PROJECT_ROOT),
            UnityFileDeleteTool(project_root=UNITY_PROJECT_ROOT),
            UnityFileListTool(project_root=UNITY_PROJECT_ROOT),
        ]
        return Agent(
            config=self.agents_config["unity_developer"],
            tools=file_tools,
            verbose=True,
        )

    @agent
    def writer(self) -> Agent:
        return Agent(
            config=self.agents_config["writer"],
            verbose=True,
        )

    # ── Task 定义 ─────────────────────────────────────────

    @task
    def research_task(self) -> Task:
        return Task(config=self.tasks_config["research_task"])

    @task
    def development_task(self) -> Task:
        return Task(config=self.tasks_config["development_task"])

    @task
    def summarize_task(self) -> Task:
        return Task(
            config=self.tasks_config["summarize_task"],
            output_file="output/report.md",
        )

    # ── Crew 组装 ─────────────────────────────────────────

    @crew
    def crew(self) -> Crew:
        return Crew(
            agents=self.agents,
            tasks=self.tasks,
            process=Process.sequential,
            verbose=True,
        )
