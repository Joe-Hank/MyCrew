#!/usr/bin/env python
"""
CrewAI Workflow — 入口模块
=========================

Harness 新架构主入口：
  1. 列出可执行任务（当前：NPC Dialogue）
  2. 用户选择任务
  3. 支持 /method 命令查看执行模式（当前：Harness）
  4. 启动 Harness 状态机编排

权限控制和 MCP 管理在启动时自动初始化。
所有 stdout/stderr 自动镜像到 output/logs/ 下的日志文件。
"""

import io
import os
import sys
from datetime import datetime
from pathlib import Path

# ── 编码修复（Windows GBK 环境） ────────────────────────────
if sys.platform == "win32":
    for stream_name in ("stdout", "stderr"):
        stream = getattr(sys, stream_name)
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
        else:
            setattr(
                sys,
                stream_name,
                io.TextIOWrapper(
                    stream.buffer, encoding="utf-8", errors="replace"
                ),
            )

from dotenv import load_dotenv

load_dotenv()

from crewai_workflow.path_config import get_allowed_roots
from crewai_workflow.permissions import OpType, PermissionManager, PermissionPolicy


# ── Tee: 同时输出到终端和日志文件 ────────────────────────────
class _TeeWriter:
    """将写入同时发送到原始流和日志文件"""

    def __init__(self, original, log_file):
        self._original = original
        self._log_file = log_file

    def write(self, text):
        self._original.write(text)
        self._original.flush()
        try:
            self._log_file.write(text)
            self._log_file.flush()
        except Exception:
            pass

    def flush(self):
        self._original.flush()
        try:
            self._log_file.flush()
        except Exception:
            pass

    def fileno(self):
        return self._original.fileno()

    @property
    def encoding(self):
        return self._original.encoding

    def isatty(self):
        return self._original.isatty()


def _setup_logging() -> Path:
    """启动日志镜像，返回日志文件路径"""
    log_dir = Path("output/logs")
    log_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_path = log_dir / f"run_{timestamp}.log"
    log_file = open(log_path, "w", encoding="utf-8")

    sys.stdout = _TeeWriter(sys.stdout, log_file)
    sys.stderr = _TeeWriter(sys.stderr, log_file)

    print(f"[Log] Output mirrored to {log_path}")
    return log_path


# ── 初始化 ─────────────────────────────────────────���─────────

def _init_permissions(flow_name: str) -> PermissionManager:
    allowed = get_allowed_roots(flow_name)
    policy = PermissionPolicy(
        allowed_roots=allowed,
        allowed_ops=[OpType.READ, OpType.CREATE, OpType.MODIFY, OpType.DELETE],
        require_confirm_on_delete=True,
        require_confirm_on_high_risk=True,
        max_files_per_batch=20,
    )
    pm = PermissionManager.init(policy)
    print(f"[Permission] Active | Roots: {allowed}")
    return pm


def _bootstrap(flow_name: str = "simple"):
    log_path = _setup_logging()
    Path("output").mkdir(exist_ok=True)
    Path("output/logs").mkdir(exist_ok=True)
    pm = _init_permissions(flow_name)
    print("-" * 50)
    return pm, log_path


def _run_preflight(flow_name: str) -> bool:
    from crewai_workflow.preflight import run_preflight
    return run_preflight(flow_name)


# ── 主入口 ───────────────────────────────────────────────────

# ── 已删除过时流程 ────────────────────────────────────────
# 删除原因：GameDevFlow, CompleteProcessFlow 是过时架构
# 现在统一使用 Harness（新架构）


def _get_available_tasks() -> dict[str, dict]:
    """返回所有可执行任务的元数据"""
    return {
        "npc_dialogue": {
            "name": "NPC Dialogue + Phi-4 Mini ONNX",
            "description": "对话窗口 + 本地推理 (6 Agent / 5 Crew)",
        },
    }


def _get_execution_modes() -> dict[str, str]:
    """返回可用的执行模式"""
    return {
        "harness": "Harness — 状态机编排 + 程序化 QA + DAG 调度 [DEFAULT]",
    }


def _show_method_menu() -> None:
    """显示执行模式菜单"""
    modes = _get_execution_modes()
    print("\n" + "-" * 70)
    print("  执行模式")
    print("-" * 70)
    print()
    
    for key, desc in modes.items():
        print(f"  • {desc}")
    
    print()
    print("  说明：当前仅 Harness 模式可用（新架构，推荐使用）")
    print("-" * 70)


def run_npc_dialogue():
    """执行 NPC Dialogue + Phi-4 Mini ONNX 项目（旧架构 Flow）"""
    print("\n" + "=" * 70)
    print("  NPC Dialogue + Phi-4 Mini ONNX 工作流")
    print("=" * 70)
    print("\n  工作流信息:")
    print("    • 执行模式: CrewAI Flow API (旧架构)")
    print("    • 涉及 Agent: 6 个 (PM, PSM, TA, Unity Dev, UI/UX, QA)")
    print("    • Crew: 5 个 (Planning, Structure, Impl, Integration, QA)")
    print("    • 阶段: 4 个 (PM拆解 → PSM结构 → 实现 → QA)")
    print("\n" + "-" * 70 + "\n")

    log_path = _setup_logging()
    _init_permissions("npc_dialogue")

    try:
        from crewai_workflow.flow import NpcDialogueFlow

        flow = NpcDialogueFlow()
        result = flow.kickoff()

        print(f"\n[NPC Dialogue] 工作流完成")
        print(f"[NPC Dialogue] 完整日志: {log_path}\n")
        return result

    except Exception as e:
        print(f"\n[ERROR] {e}")
        print(f"[ERROR] 完整日志: {log_path}\n")
        return None


def run_harness_with_instruction():
    """通过 Harness 执行任务 — 需要指令 YAML 文件"""
    print("\n" + "=" * 70)
    print("  Harness — 新架构执行模式")
    print("=" * 70)
    print("\n  说明:")
    print("    • 执行模式: Harness 状态机编排（新架构）")
    print("    • 支持: DAG 依赖 + 程序化 QA + 断点续传")
    print("    • 需要: 指令 YAML 文件或检查点文件")
    print("\n" + "-" * 70 + "\n")

    instruction_path = input("  请输入指令文件路径（或检查点路径）: ").strip()
    if not instruction_path:
        print("  [取消] 未提供文件路径\n")
        return None

    from pathlib import Path
    instr_file = Path(instruction_path)

    if not instr_file.exists():
        print(f"  [错误] 文件不存在: {instruction_path}\n")
        return None

    log_path = _setup_logging()
    _init_permissions("simple")

    from crewai_workflow.harness import Harness

    # 判断是恢复还是新启动
    if instr_file.name == "project_state.yaml" or "checkpoint" in instr_file.name:
        print(f"  [Harness] 从检查点恢复: {instruction_path}\n")
        result = Harness.resume(instruction_path)
    else:
        project_name = instr_file.stem
        print(f"  [Harness] 启动新项目: {project_name}")
        print(f"  [Harness] 指令文件: {instruction_path}\n")

        harness = Harness(
            instruction_path=instruction_path,
            project_name=project_name,
        )
        result = harness.run()

    print(f"\n[Harness] 最终状态: {result.get('state', '?')}")
    print(f"[Harness] 项目目录: {result.get('project_dir', '?')}")
    print(f"[Harness] 完整日志: {log_path}\n")
    return result


def _interactive_menu():
    """主菜单 — Harness 新架构工作流"""
    while True:
        print("\n" + "=" * 70)
        print("  CrewAI Workflow — 主菜单")
        print("=" * 70)
        print()
        print("  可执行任务:")
        print("    1. NPC Dialogue           — Phi-4 Mini ONNX 对话窗口")
        print()
        print("  执行模式:")
        print("    /method                   — 查看执行模式信息")
        print("    /harness <指令文件>       — 使用 Harness 执行指令")
        print()
        print("  其他:")
        print("    /resume <检查点文件>      — 恢复中断项目")
        print("    0. 退出")
        print()
        print("=" * 70)

        try:
            choice = input("  请选择: ").strip()
            
            if choice == "0":
                print("  退出。\n")
                return
            
            if choice == "1":
                run_npc_dialogue()
                print("\n  按 Enter 返回菜单...")
                input()
                continue
            
            if choice == "/method":
                _show_method_menu()
                print("\n  按 Enter 返回菜单...")
                input()
                continue
            
            if choice.startswith("/harness"):
                run_harness_with_instruction()
                print("\n  按 Enter 返回菜单...")
                input()
                continue
            
            if choice.startswith("/resume"):
                parts = choice.split(maxsplit=1)
                if len(parts) > 1:
                    checkpoint_path = parts[1]
                else:
                    checkpoint_path = input("  请输入检查点文件路径: ").strip()
                
                if checkpoint_path:
                    log_path = _setup_logging()
                    _init_permissions("simple")
                    from crewai_workflow.harness import Harness
                    result = Harness.resume(checkpoint_path)
                    print(f"\n[Harness] 最终状态: {result.get('state', '?')}")
                    print(f"[Harness] 完整日志: {log_path}\n")
                    print("  按 Enter 返回菜单...")
                    input()
                continue
            
            print("  命令无效，请重新输入")
            
        except (EOFError, KeyboardInterrupt):
            print("\n  退出。\n")
            return


if __name__ == "__main__":
    _interactive_menu()
