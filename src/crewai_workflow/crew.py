"""
CrewAI Workflow — 向后兼容模块
==============================

保留 CrewaiWorkflow 类供 `crewai` CLI 和旧脚本使用。
新代码应使用 crewai_workflow.flow.GameDevFlow 或
crewai_workflow.crews 中的独立 Crew 构建函数。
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
    向后兼容的单体 Crew 定义。

    新的架构使用 GameDevFlow 编排 6 个独立 Crew：
    - PlanningCrew  (project_manager)
    - DesignCrew    (system_designer, level_designer, narrative_designer)
    - ArtCrew       (art_director, concept_artist, modeler_3d, animator, vfx_artist, ui_ux_designer)
    - TechCrew      (technical_artist, unity_developer)
    - AudioCrew     (audio_designer)
    - QACrew        (qa_engineer, project_manager)

    请使用 `python -m crewai_workflow.main` 启动新工作流。
    """

    # ── Agents ─────────────────────────────────────────────

    @agent
    def project_manager(self) -> Agent:
        return Agent(config=self.agents_config["project_manager"], tools=[WebSearchTool()], verbose=True)

    @agent
    def system_designer(self) -> Agent:
        return Agent(config=self.agents_config["system_designer"], tools=[WebSearchTool()], verbose=True)

    @agent
    def level_designer(self) -> Agent:
        return Agent(config=self.agents_config["level_designer"], tools=[WebSearchTool()], verbose=True)

    @agent
    def narrative_designer(self) -> Agent:
        return Agent(config=self.agents_config["narrative_designer"], tools=[WebSearchTool()], verbose=True)

    @agent
    def technical_artist(self) -> Agent:
        return Agent(
            config=self.agents_config["technical_artist"],
            tools=[UnityFileReadTool(project_root=UNITY_PROJECT_ROOT), UnityFileListTool(project_root=UNITY_PROJECT_ROOT), WebSearchTool()],
            verbose=True,
        )

    @agent
    def unity_developer(self) -> Agent:
        return Agent(
            config=self.agents_config["unity_developer"],
            tools=[
                UnityFileReadTool(project_root=UNITY_PROJECT_ROOT),
                UnityFileWriteTool(project_root=UNITY_PROJECT_ROOT),
                UnityFileDeleteTool(project_root=UNITY_PROJECT_ROOT),
                UnityFileListTool(project_root=UNITY_PROJECT_ROOT),
            ],
            verbose=True,
        )

    @agent
    def qa_engineer(self) -> Agent:
        return Agent(
            config=self.agents_config["qa_engineer"],
            tools=[UnityFileReadTool(project_root=UNITY_PROJECT_ROOT), UnityFileListTool(project_root=UNITY_PROJECT_ROOT), WebSearchTool()],
            verbose=True,
        )

    @agent
    def art_director(self) -> Agent:
        return Agent(config=self.agents_config["art_director"], tools=[WebSearchTool()], verbose=True)

    @agent
    def concept_artist(self) -> Agent:
        return Agent(config=self.agents_config["concept_artist"], tools=[WebSearchTool()], verbose=True)

    @agent
    def modeler_3d(self) -> Agent:
        return Agent(config=self.agents_config["modeler_3d"], tools=[WebSearchTool()], verbose=True)

    @agent
    def animator(self) -> Agent:
        return Agent(config=self.agents_config["animator"], tools=[WebSearchTool()], verbose=True)

    @agent
    def vfx_artist(self) -> Agent:
        return Agent(config=self.agents_config["vfx_artist"], tools=[WebSearchTool()], verbose=True)

    @agent
    def ui_ux_designer(self) -> Agent:
        return Agent(config=self.agents_config["ui_ux_designer"], tools=[WebSearchTool()], verbose=True)

    @agent
    def audio_designer(self) -> Agent:
        return Agent(config=self.agents_config["audio_designer"], tools=[WebSearchTool()], verbose=True)

    # ── Tasks ──────────────────────────────────────────────

    @task
    def project_planning_task(self) -> Task:
        return Task(config=self.tasks_config["project_planning_task"])

    @task
    def system_design_task(self) -> Task:
        return Task(config=self.tasks_config["system_design_task"])

    @task
    def level_design_task(self) -> Task:
        return Task(config=self.tasks_config["level_design_task"])

    @task
    def narrative_design_task(self) -> Task:
        return Task(config=self.tasks_config["narrative_design_task"])

    @task
    def technical_pipeline_task(self) -> Task:
        return Task(config=self.tasks_config["technical_pipeline_task"])

    @task
    def unity_implementation_task(self) -> Task:
        return Task(config=self.tasks_config["unity_implementation_task"])

    @task
    def quality_assurance_task(self) -> Task:
        return Task(config=self.tasks_config["quality_assurance_task"])

    @task
    def art_direction_task(self) -> Task:
        return Task(config=self.tasks_config["art_direction_task"])

    @task
    def concept_art_task(self) -> Task:
        return Task(config=self.tasks_config["concept_art_task"])

    @task
    def modeling_task(self) -> Task:
        return Task(config=self.tasks_config["modeling_task"])

    @task
    def animation_task(self) -> Task:
        return Task(config=self.tasks_config["animation_task"])

    @task
    def vfx_task(self) -> Task:
        return Task(config=self.tasks_config["vfx_task"])

    @task
    def ui_ux_design_task(self) -> Task:
        return Task(config=self.tasks_config["ui_ux_design_task"])

    @task
    def audio_design_task(self) -> Task:
        return Task(config=self.tasks_config["audio_design_task"])

    # ── Crew ───────────────────────────────────────────────

    @crew
    def crew(self) -> Crew:
        return Crew(
            agents=self.agents,
            tasks=self.tasks,
            process=Process.sequential,
            verbose=True,
        )
