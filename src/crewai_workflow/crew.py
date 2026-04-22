"""CrewAI Workflow — Crew 定义模块。"""

from crewai import Agent, Crew, Process, Task
from crewai.project import CrewBase, agent, crew, task

from crewai_workflow.tools.web_search_tool import WebSearchTool


@CrewBase
class CrewaiWorkflow:
    """研究→总结 多 Agent 工作流。

    config/ 目录下的 agents.yaml 和 tasks.yaml 由 @CrewBase 自动加载。
    """

    @agent
    def researcher(self) -> Agent:
        return Agent(
            config=self.agents_config["researcher"],
            tools=[WebSearchTool()],
            verbose=True,
        )

    @agent
    def writer(self) -> Agent:
        return Agent(
            config=self.agents_config["writer"],
            verbose=True,
        )

    @task
    def research_task(self) -> Task:
        return Task(
            config=self.tasks_config["research_task"],
        )

    @task
    def summarize_task(self) -> Task:
        return Task(
            config=self.tasks_config["summarize_task"],
            output_file="output/report.md",
        )

    @crew
    def crew(self) -> Crew:
        """组装 Crew。

        切换为层级执行模式：
            process=Process.hierarchical,
            manager_llm="gpt-4o",  # 层级模式需要 manager LLM
        """
        return Crew(
            agents=self.agents,
            tasks=self.tasks,
            process=Process.sequential,
            verbose=True,
        )
