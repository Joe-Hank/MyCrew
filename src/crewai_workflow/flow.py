"""
NPC Dialogue Flow — Phi-4 Mini ONNX 对话窗口工作流
===================================================

仅保留 NPC Dialogue 专用流程，作为当前唯一生产可用工作流。
"""

import traceback
from pathlib import Path
from typing import Any, Callable

from crewai.flow.flow import Flow, listen, start
from pydantic import BaseModel

from crewai_workflow.path_config import get_flow_paths
from crewai_workflow.run_history import get_latest_run_summary, ensure_manual_notes_file
from crewai_workflow.crews import (
    build_npc_dialogue_impl_crew,
    build_npc_dialogue_planning_crew,
    build_npc_dialogue_qa_crew,
    build_npc_dialogue_structure_crew,
)


def _resilient_kickoff(
    crew_builder: Callable,
    inputs: dict[str, Any] | None = None,
    label: str = "Crew",
) -> Any:
    """执行 crew.kickoff()，环境错误时暂停等待用户修复后重试，不终止流程。

    捕获 MCP 连接超时、API 鉴权失败等环境类异常，
    提示用户修复后按 r 重试或 q 终止。
    """
    while True:
        try:
            crew = crew_builder()
            return crew.kickoff(inputs=inputs or {})
        except Exception as e:
            err_msg = str(e)
            tb = traceback.format_exc()
            print("\n" + "!" * 60)
            print(f"  [{label}] 执行出错 — 等待修复")
            print("!" * 60)
            print(f"\n  错误信息：{err_msg[:500]}")

            if "timed out" in err_msg.lower() or "mcp" in err_msg.lower():
                print("\n  [提示] 可能是 MCP 服务未启动（如 Blender / Unity / ComfyUI）。")
                print("  请启动对应软件并确保 MCP 插件已安装，然后重试。")
            elif "401" in err_msg or "api_key" in err_msg.lower():
                print("\n  [提示] API Key 鉴权失败，请检查 .env 中的 Key 配置。")
            else:
                print(f"\n  [完整堆栈]\n{tb[-1000:]}")

            print("\n" + "-" * 60)
            print("  输入 r 重试，输入 q 终止流程。")
            print("-" * 60)

            while True:
                try:
                    choice = input("\n  >> ").strip().lower()
                    if choice in ("r", "retry", "重试"):
                        print("  -> 重试中...\n")
                        break
                    if choice in ("q", "quit", "终止"):
                        print("  -> 终止\n")
                        raise
                    print("  输入 r（重试）或 q（终止）")
                except (EOFError, KeyboardInterrupt):
                    print("\n  -> 中断\n")
                    raise


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#  NPC Dialogue Flow — Phi-4 Mini ONNX 对话窗口（精简专用流程）
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


class NpcDialogueState(BaseModel):
    """NPC Dialogue Flow 状态"""
    planning_output: str = ""
    structure_output: str = ""
    impl_output: str = ""
    qa_output: str = ""
    debug_iterations: int = 0
    max_debug_iterations: int = 3


class NpcDialogueFlow(Flow[NpcDialogueState]):
    """
    NPC 对话 + Phi-4 Mini ONNX 专用工作流（精简组合）

    仅调用 6 个 Agent：PM, PSM, TA, Unity Dev, UI/UX, QA
    排除 9 个无关 Agent：设计三人组、美术五人组（除UI）、音频

    流程（4 阶段）：
      PM(路由拆解) → PSM(文件结构) → 实现(TA→UDev→UI→UDev集成) → QA(测试→debug循环)

    三大原则落地：
      克制发散 — 每个任务 yaml 含"不要做的事"约束清单 + FILE MANIFEST 路径约束
      按需组建 — 5 个精简 crew，非标准全员出动
      路由拆解组合 — PM 全局路由，PSM 统一文件结构，每个 crew 有入口/出口标注
    """

    def _path_inputs(self) -> dict[str, str]:
        """返回路径变量 dict，用于注入到 crew kickoff inputs"""
        paths = get_flow_paths("npc_dialogue")
        knowledge_dir = str(Path(__file__).parent / "knowledge")
        ensure_manual_notes_file()
        return {
            "unity_project_root": paths.get("unity_project_root", ""),
            "model_source_root": paths.get("model_source_root", ""),
            "model_onnx_subdir": paths.get("model_onnx_subdir", ""),
            "model_onnx_filename": paths.get("model_onnx_filename", "model.onnx"),
            "knowledge_base_path": knowledge_dir,
            "previous_run_summary": get_latest_run_summary(),
        }

    def _pm_report(self, phase: str, phase_num: str, summary: str):
        """PM 中文报告 + 暂停等待用户确认"""
        print("\n" + "=" * 60)
        print(f"  [PM 报告] {phase} ({phase_num})")
        print("=" * 60)
        print()
        print(summary)
        print()
        print("-" * 60)
        print("  流程已暂停。输入 c 继续，q 终止。")
        print("-" * 60)

        while True:
            try:
                choice = input("\n  >> ").strip().lower()
                if choice in ("", "c", "continue"):
                    print("  -> 继续\n")
                    return True
                if choice in ("q", "quit"):
                    print("  -> 终止\n")
                    return False
                print("  输入 c 或 q")
            except (EOFError, KeyboardInterrupt):
                print("\n  -> 中断\n")
                return False

    # ── Phase 1: PM 路由拆解 ────────────────────────────────

    @start()
    def nd_planning(self):
        """PM 解析 PRD，拆解为 crew 级指令"""
        print("\n>>> [NPC Dialogue] 阶段 1/3: PM 规划 — 解析 PRD、拆解指令 <<<\n")

        result = _resilient_kickoff(
            build_npc_dialogue_planning_crew,
            inputs=self._path_inputs(),
            label="NPC-Planning",
        )
        self.state.planning_output = str(result)

        proceed = self._pm_report(
            "PRD 解析与任务拆解完成",
            "阶段 1/3",
            f"PM 已将 PRD 拆解为 Implementation Crew 和 QA Crew 的指令包。\n\n"
            f"参与团队：\n"
            f"  - Implementation Crew: technical_artist + unity_developer + ui_ux_designer\n"
            f"  - QA Crew: qa_engineer + project_manager\n"
            f"  - 排除: 设计、美术(除UI)、音频全部团队\n\n"
            f"拆解结果：\n{str(result)[:2000]}"
        )
        if not proceed:
            return "TERMINATED"
        return result

    # ── Phase 1.5: 文件结构规划 ────────────────────────────

    @listen(nd_planning)
    def nd_structure(self):
        """Structure Manager 读取项目目录，产出 FILE MANIFEST"""
        if "TERMINATED" in self.state.planning_output:
            return "TERMINATED"

        print("\n>>> [NPC Dialogue] 阶段 1.5/3: 文件结构规划 <<<\n")

        result = _resilient_kickoff(
            build_npc_dialogue_structure_crew,
            inputs={**self._path_inputs(), "pm_instructions": self.state.planning_output},
            label="NPC-Structure",
        )
        self.state.structure_output = str(result)

        proceed = self._pm_report(
            "文件结构规划完成",
            "阶段 1.5/3",
            f"Structure Manager 已产出 FILE MANIFEST。\n"
            f"后续所有 Agent 将严格按此清单创建文件。\n\n"
            f"清单内容：\n{str(result)[:2000]}"
        )
        if not proceed:
            return "TERMINATED"
        return result

    # ── Phase 2: 实现（TA → UDev → UI → UDev 集成）─────────

    @listen(nd_structure)
    def nd_implementation(self):
        """Implementation Crew 顺序执行"""
        if "TERMINATED" in self.state.structure_output:
            return "TERMINATED"

        print("\n>>> [NPC Dialogue] 阶段 2/3: 实现 — TA + Unity Dev + UI/UX <<<\n")
        print("  执行顺序：模型部署 → Sentis 推理 + 对话管理 → 对话 UI → 集成验证\n")

        result = _resilient_kickoff(
            build_npc_dialogue_impl_crew,
            inputs={
                **self._path_inputs(),
                "pm_instructions": self.state.planning_output,
                "file_manifest": self.state.structure_output,
            },
            label="NPC-Impl",
        )
        self.state.impl_output = str(result)

        proceed = self._pm_report(
            "实现阶段完成",
            "阶段 2/3",
            f"Implementation Crew 已完成全部交付物。\n"
            f"下一步进入功能测试（仅测试功能，不评价视觉/内容质量）。\n\n"
            f"产出摘要：\n{str(result)[:2000]}"
        )
        if not proceed:
            return "TERMINATED"
        return result

    # ── Phase 3: QA + Debug 循环 ────────────────────────────

    @listen(nd_implementation)
    def nd_qa_loop(self):
        """QA 功能测试，FAIL 则 debug 循环"""
        if "TERMINATED" in self.state.impl_output:
            return "TERMINATED"

        max_retries = self.state.max_debug_iterations

        for attempt in range(max_retries + 1):
            label = "首次测试" if attempt == 0 else f"第 {attempt} 次回归测试"
            print(f"\n>>> [NPC Dialogue] 阶段 3/3: 功能测试 — {label} <<<\n")

            qa_result = _resilient_kickoff(
                build_npc_dialogue_qa_crew,
                inputs={
                    **self._path_inputs(),
                    "impl_output": self.state.impl_output,
                    "file_manifest": self.state.structure_output,
                },
                label="NPC-QA",
            )
            qa_text = str(qa_result)
            self.state.qa_output = qa_text
            self.state.debug_iterations = attempt

            if "PASS" in qa_text.upper():
                self._pm_report(
                    "功能测试通过",
                    "阶段 3/3 — 完成",
                    f"判定：PASS\n\n"
                    f"测试报告：\n{qa_text[:2000]}"
                )
                print("\n" + "=" * 60)
                print("  [NPC Dialogue] 工作流执行完毕")
                print("=" * 60 + "\n")
                return qa_result

            if attempt < max_retries:
                proceed = self._pm_report(
                    f"功能测试未通过（{attempt + 1}/{max_retries + 1}）",
                    "阶段 3/3 — Debug",
                    f"判定：FAIL — 启动 debug 修复。\n\n"
                    f"测试报告：\n{qa_text[:2000]}"
                )
                if not proceed:
                    return "TERMINATED"

                print(f"\n>>> [NPC Dialogue] Debug 修复 — 第 {attempt + 1} 轮 <<<\n")
                fix_result = _resilient_kickoff(
                    build_npc_dialogue_debug_crew,
                    inputs={
                        **self._path_inputs(),
                        "qa_report": self.state.qa_output,
                        "file_manifest": self.state.structure_output,
                    },
                    label="NPC-Debug",
                )

                self._pm_report(
                    f"Debug 修复完成（第 {attempt + 1} 轮）",
                    "即将回归测试",
                    f"修复报告：\n{str(fix_result)[:2000]}"
                )
            else:
                self._pm_report(
                    f"已达最大重试次数（{max_retries}）",
                    "需人工介入",
                    f"判定：FAIL — 需人工介入。\n\n"
                    f"最终报告：\n{qa_text[:2000]}"
                )

        return qa_result
