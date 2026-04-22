"""
CrewAI Workflow — Crew 定义模块
===============================

本文件是整个工作流的核心，定义了：
  - Agent（智能体）：谁来干活，各自什么角色
  - Task（任务）：    具体要干什么事
  - Crew（团队）：    怎么把 Agent 和 Task 组装起来执行

关键机制：
  @CrewBase 装饰器会自动从同级 config/ 目录加载：
    - config/agents.yaml → self.agents_config
    - config/tasks.yaml  → self.tasks_config
  因此 Agent 的角色、目标、背景故事等都在 YAML 中维护，
  代码层只负责组装逻辑和工具绑定。
"""

from crewai import Agent, Crew, Process, Task
from crewai.project import CrewBase, agent, crew, task

from crewai_workflow.tools.web_search_tool import WebSearchTool


@CrewBase
class CrewaiWorkflow:
    """
    研究→总结 多 Agent 工作流。

    工作流程（Sequential 顺序执行）：
      ┌────────────┐      ┌─────────────┐
      │ Researcher │ ───→ │   Writer    │
      │ 调研主题   │      │ 撰写报告   │
      └────────────┘      └─────────────┘
           ↓                     ↓
      research_task         summarize_task
                                 ↓
                          output/report.md
    """

    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
    #  Agent 定义 — 每个 @agent 方法对应一个智能体
    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

    @agent
    def researcher(self) -> Agent:
        """
        研究员 Agent — 负责对给定主题进行深度调研。

        - 角色/目标/背景 从 config/agents.yaml 的 'researcher' 键读取
        - 绑定了 WebSearchTool 用于搜索信息
        - verbose=True 会在终端打印思考过程
        """
        return Agent(
            config=self.agents_config["researcher"],  # YAML 中的角色配置
            tools=[WebSearchTool()],                   # 可用工具列表
            verbose=True,                              # 打印执行细节
        )

    @agent
    def writer(self) -> Agent:
        """
        写手 Agent — 负责将调研结果整理为结构化报告。

        - 角色/目标/背景 从 config/agents.yaml 的 'writer' 键读取
        - 不需要额外工具，直接处理上游 Agent 的输出
        """
        return Agent(
            config=self.agents_config["writer"],
            verbose=True,
        )

    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
    #  Task 定义 — 每个 @task 方法对应一个具体任务
    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

    @task
    def research_task(self) -> Task:
        """
        调研任务 — 对 {topic} 进行全面调研。

        任务描述和期望输出格式在 config/tasks.yaml 的
        'research_task' 键中定义。YAML 中的 agent 字段
        会自动关联到上面定义的 researcher Agent。
        """
        return Task(
            config=self.tasks_config["research_task"],
        )

    @task
    def summarize_task(self) -> Task:
        """
        总结任务 — 将调研成果整理为 Markdown 报告。

        - output_file: 指定结果输出文件路径
        - 在顺序模式下，本任务接收 research_task 的输出作为上下文
        """
        return Task(
            config=self.tasks_config["summarize_task"],
            output_file="output/report.md",  # 最终报告输出位置
        )

    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
    #  Crew 组装 — 将 Agent 和 Task 组合为可执行的团队
    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

    @crew
    def crew(self) -> Crew:
        """
        组装并返回 Crew 实例。

        当前使用顺序执行模式 (Sequential)：
          Task 按定义顺序依次执行，前一个 Task 的输出
          自动传递给下一个 Task 作为上下文。

        如需切换为层级模式 (Hierarchical)：
          将 process 参数改为 Process.hierarchical，
          并添加 manager_llm 参数指定管理者模型，例如：
            process=Process.hierarchical,
            manager_llm="gpt-4o",
          层级模式下会有一个 Manager Agent 自动分配任务。
        """
        return Crew(
            agents=self.agents,            # 自动收集所有 @agent 方法
            tasks=self.tasks,              # 自动收集所有 @task 方法
            process=Process.sequential,    # 顺序执行模式
            verbose=True,                  # 打印执行过程
        )
