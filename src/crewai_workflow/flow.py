"""
GameDevFlow — Unity 游戏开发工作流编排
======================================

使用 CrewAI Flow API 编排多个 Crew 的执行顺序。
支持两种工作流模式：

Simple Flow (简单模式 — 独立/原型/Game Jam):
  Planning → Design → Production(Art+Tech) → Polish(Audio+QA)

Complex Flow (复杂模式 — 完整生产):
  Planning → Design → [Art | Tech | Audio 并行] → Integration → QA → Final Review
"""

from pathlib import Path

from crewai.flow.flow import Flow, listen, router, start
from pydantic import BaseModel

from crewai_workflow.crews import (
    build_art_crew,
    build_audio_crew,
    build_design_crew,
    build_planning_crew,
    build_qa_crew,
    build_tech_crew,
)


class GameDevState(BaseModel):
    """Flow 状态，在各步骤间传递"""
    task_file: str = ""
    complexity: str = ""  # "simple" or "complex"
    project_summary: str = ""
    design_output: str = ""
    art_output: str = ""
    tech_output: str = ""
    audio_output: str = ""
    qa_output: str = ""


class GameDevFlow(Flow[GameDevState]):
    """
    Unity 游戏开发工作流。

    第一步由 PM 向用户询问要执行的任务文件，
    然后根据项目复杂度自动选择 Simple 或 Complex 流程。
    """

    # ── Step 1: PM 咨询用户 ──────────────────────────────────

    @start()
    def consult_user(self):
        """PM 询问用户要执行哪个任务文件，并评估复杂度"""
        print("\n" + "=" * 60)
        print("  Unity Game Dev Workflow - Project Manager")
        print("=" * 60)

        # 列出可用的 task 文件
        tasks_dir = Path(__file__).parent / "config" / "tasks"
        default_files = sorted(tasks_dir.glob("*.yaml"))

        # 也扫描项目根目录下的自定义 task 文件
        project_root = Path.cwd()
        custom_files = sorted(project_root.glob("*task*.yaml")) + sorted(
            project_root.glob("*task*.yml")
        )

        all_files = []
        print("\n  Available task configurations:\n")
        print("  [Built-in]")
        for i, f in enumerate(default_files, 1):
            print(f"    {i}. {f.name}")
            all_files.append(f)

        if custom_files:
            print("\n  [Custom]")
            for j, f in enumerate(custom_files, len(default_files) + 1):
                print(f"    {j}. {f.name}")
                all_files.append(f)

        print(f"\n    0. Run ALL phases (full pipeline)")
        print()

        # 用户选择
        while True:
            try:
                choice = input("  Select task file number (0 for full pipeline): ").strip()
                idx = int(choice)
                if idx == 0:
                    self.state.task_file = "ALL"
                    break
                if 1 <= idx <= len(all_files):
                    self.state.task_file = str(all_files[idx - 1])
                    break
                print(f"  Please enter 0-{len(all_files)}")
            except (ValueError, EOFError, KeyboardInterrupt):
                print("\n  Defaulting to full pipeline.")
                self.state.task_file = "ALL"
                break

        # 评估复杂度
        print("\n  Project complexity assessment:")
        print("    1. Simple  (indie/prototype/game jam, small scope)")
        print("    2. Complex (full production, multiple departments)")
        print()

        while True:
            try:
                c = input("  Select complexity (1=Simple, 2=Complex): ").strip()
                if c in ("1", "simple", "s"):
                    self.state.complexity = "simple"
                    break
                if c in ("2", "complex", "c"):
                    self.state.complexity = "complex"
                    break
                print("  Please enter 1 or 2")
            except (EOFError, KeyboardInterrupt):
                self.state.complexity = "simple"
                break

        print(f"\n  >> Task: {self.state.task_file}")
        print(f"  >> Complexity: {self.state.complexity.upper()}")
        print("=" * 60 + "\n")

        return self.state.complexity

    # ── Step 2: 路由到对应流程 ────────────────────────────────

    @router(consult_user)
    def route_by_complexity(self):
        if self.state.complexity == "simple":
            return "simple_flow"
        return "complex_flow"

    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
    #  Simple Flow: Planning → Design → Production → QA
    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

    @listen("simple_flow")
    def simple_planning(self):
        """[Simple] 阶段1: 项目规划"""
        print("\n>>> [Simple Flow] Phase 1/4: Planning <<<\n")
        crew = build_planning_crew()
        result = crew.kickoff()
        self.state.project_summary = str(result)
        return result

    @listen(simple_planning)
    def simple_design(self):
        """[Simple] 阶段2: 策划设计"""
        print("\n>>> [Simple Flow] Phase 2/4: Design <<<\n")
        crew = build_design_crew()
        result = crew.kickoff()
        self.state.design_output = str(result)
        return result

    @listen(simple_design)
    def simple_production(self):
        """[Simple] 阶段3: Art + Tech 合并生产"""
        print("\n>>> [Simple Flow] Phase 3/4: Production (Art + Tech) <<<\n")
        art_result = build_art_crew().kickoff()
        tech_result = build_tech_crew().kickoff()
        self.state.art_output = str(art_result)
        self.state.tech_output = str(tech_result)
        return f"Art: {art_result}\nTech: {tech_result}"

    @listen(simple_production)
    def simple_polish_and_qa(self):
        """[Simple] 阶段4: Audio + QA 收尾"""
        print("\n>>> [Simple Flow] Phase 4/4: Polish & QA <<<\n")
        audio_result = build_audio_crew().kickoff()
        qa_result = build_qa_crew().kickoff()
        self.state.audio_output = str(audio_result)
        self.state.qa_output = str(qa_result)
        return f"Audio: {audio_result}\nQA: {qa_result}"

    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
    #  Complex Flow: Planning → Design → [Art|Tech|Audio] → Integration → QA
    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

    @listen("complex_flow")
    def complex_planning(self):
        """[Complex] 阶段1: 项目规划"""
        print("\n>>> [Complex Flow] Phase 1/5: Planning <<<\n")
        crew = build_planning_crew()
        result = crew.kickoff()
        self.state.project_summary = str(result)
        return result

    @listen(complex_planning)
    def complex_design(self):
        """[Complex] 阶段2: 策划设计（Pre-Production）"""
        print("\n>>> [Complex Flow] Phase 2/5: Design (Pre-Production) <<<\n")
        crew = build_design_crew()
        result = crew.kickoff()
        self.state.design_output = str(result)
        return result

    @listen(complex_design)
    def complex_parallel_production(self):
        """[Complex] 阶段3: Art / Tech / Audio 并行生产"""
        print("\n>>> [Complex Flow] Phase 3/5: Parallel Production <<<\n")
        print("  Starting Art, Tech, and Audio crews...\n")

        art_result = build_art_crew().kickoff()
        self.state.art_output = str(art_result)

        tech_result = build_tech_crew().kickoff()
        self.state.tech_output = str(tech_result)

        audio_result = build_audio_crew().kickoff()
        self.state.audio_output = str(audio_result)

        return {
            "art": str(art_result),
            "tech": str(tech_result),
            "audio": str(audio_result),
        }

    @listen(complex_parallel_production)
    def complex_integration(self):
        """[Complex] 阶段4: 集成测试"""
        print("\n>>> [Complex Flow] Phase 4/5: Integration <<<\n")
        crew = build_tech_crew()
        result = crew.kickoff()
        return result

    @listen(complex_integration)
    def complex_qa(self):
        """[Complex] 阶段5: 质量保证 + 最终审核"""
        print("\n>>> [Complex Flow] Phase 5/5: QA & Final Review <<<\n")
        crew = build_qa_crew()
        result = crew.kickoff()
        self.state.qa_output = str(result)
        return result
