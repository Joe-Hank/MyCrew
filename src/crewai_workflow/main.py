#!/usr/bin/env python
"""
CrewAI Workflow — 入口模块
=========================

执行流程：
  1. MCP 全量扫描 → 展示可用性 → 重试/继续
  2. 扫描 config/instructions/ → 用户选择指令文件
  3. 解析指令交付物 → 检查文件是否已存在 → 构建 preflight 上下文
  4. 上下文传给 Planner → Planner 根据已有文件调整计划
  5. 状态机执行
"""

import io
import sys
from datetime import datetime
from pathlib import Path
from typing import Protocol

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

INSTRUCTIONS_DIR = Path(__file__).parent / "config" / "instructions"


# ── Tee: 同时输出到终端和日志文件 ────────────────────────────
class _TeeWriter:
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
    log_dir = Path("output/logs")
    log_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_path = log_dir / f"run_{timestamp}.log"
    log_file = open(log_path, "w", encoding="utf-8")
    sys.stdout = _TeeWriter(sys.stdout, log_file)
    sys.stderr = _TeeWriter(sys.stderr, log_file)
    print(f"[Log] Output mirrored to {log_path}")
    return log_path


def _init_permissions() -> PermissionManager:
    allowed = get_allowed_roots()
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


# ═══════════════════════════════════════════════════════════════
# Step 1: MCP 全量扫描
# ═══════════════════════════════════════════════════════════════

def _run_mcp_scan() -> bool:
    """扫描所有 MCP 可用性，返回是否继续"""
    from crewai_workflow.mcp_config import scan_all_mcps

    while True:
        print(f"\n{'=' * 60}")
        print("  MCP 可用性扫描")
        print(f"{'=' * 60}")

        results = scan_all_mcps()
        has_failure = False

        for name, info in results.items():
            status = info["status"]
            if status == "ok":
                print(f"  ✓ {name:12s}  {info['tools']} tools")
            elif status == "skip":
                print(f"  - {name:12s}  跳过 ({info['error']})")
            else:
                print(f"  ✗ {name:12s}  {info['error']}")
                has_failure = True

        print(f"{'=' * 60}")

        if not has_failure:
            print("  全部可用\n")
            return True

        print("  [r] 重新测试  [c] 继续  [q] 退出")
        print(f"{'=' * 60}")

        try:
            choice = input("  > ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            return False

        if choice in ("c", ""):
            return True
        if choice == "q":
            return False
        # choice == "r" or anything else → loop and rescan


# ═══════════════════════════════════════════════════════════════
# Step 2: 指令文件扫描 & 浏览
# ═══════════════════════════════════════════════════════════════

def _scan_dir(root: Path) -> tuple[list[Path], list[Path]]:
    if not root.exists():
        return [], []
    folders = sorted(
        [p for p in root.iterdir() if p.is_dir() and not p.name.startswith((".", "_"))],
        key=lambda p: p.name,
    )
    yamls = sorted(
        [p for p in root.iterdir() if p.is_file() and p.suffix in (".yaml", ".yml")],
        key=lambda p: p.name,
    )
    return folders, yamls


def _count_yamls(root: Path) -> int:
    folders, yamls = _scan_dir(root)
    total = len(yamls)
    for f in folders:
        total += _count_yamls(f)
    return total


def _browse_and_select() -> Path | str | None:
    """文件浏览器 + 命令输入。返回 Path(选中文件) / str(命令) / None(退出)"""
    current = INSTRUCTIONS_DIR

    while True:
        folders, yamls = _scan_dir(current)
        is_root = current == INSTRUCTIONS_DIR
        rel = current.relative_to(INSTRUCTIONS_DIR) if not is_root else Path(".")

        print(f"\n{'─' * 60}")
        print(f"  instructions/{rel}")
        print(f"{'─' * 60}")

        if not folders and not yamls:
            print("\n  (空 — 请将指令 YAML 放入 config/instructions/)")

        idx = 1
        index_map: dict[int, Path] = {}

        if folders:
            for f in folders:
                count = _count_yamls(f)
                print(f"  {idx}. [{f.name}/]  ({count})")
                index_map[idx] = f
                idx += 1

        if yamls:
            if folders:
                print()
            for y in yamls:
                print(f"  {idx}. {y.name}")
                index_map[idx] = y
                idx += 1

        print()
        hints = []
        if not is_root:
            hints.append("[b]返回上级")
        hints.append("[0]退出")
        hints.append("[/resume]恢复")
        hints.append("[/path]指定路径")
        print(f"  {' '.join(hints)}")
        print(f"{'─' * 60}")

        try:
            choice = input("  > ").strip()
        except (EOFError, KeyboardInterrupt):
            return None

        if choice == "0":
            return None
        if choice == "b" and not is_root:
            current = current.parent
            continue

        if choice.startswith("/resume"):
            parts = choice.split(maxsplit=1)
            if len(parts) > 1:
                return f"__RESUME__:{parts[1]}"
            try:
                cp = input("  检查点路径: ").strip()
            except (EOFError, KeyboardInterrupt):
                continue
            if cp:
                return f"__RESUME__:{cp}"
            continue

        if choice.startswith("/path"):
            parts = choice.split(maxsplit=1)
            if len(parts) > 1:
                return f"__PATH__:{parts[1]}"
            try:
                raw = input("  指令文件路径: ").strip()
            except (EOFError, KeyboardInterrupt):
                continue
            if raw:
                return f"__PATH__:{raw}"
            continue

        try:
            num = int(choice)
        except ValueError:
            print("  无效输入")
            continue

        if num not in index_map:
            print("  序号不存在")
            continue

        selected = index_map[num]
        if selected.is_dir():
            current = selected
            continue

        return selected


# ═══════════════════════════════════════════════════════════════
# Step 3: 文件预检 & 预览确认
# ═══════════════════════════════════════════════════════════════

def _file_preflight_and_confirm(yaml_path: Path) -> tuple[bool, str]:
    """
    扫描指令文件的交付物路径，展示预检结果，用户确认。

    返回 (是否继续, preflight上下文文本)
    """
    from crewai_workflow.preflight import scan_instruction_deliverables

    # 预览指令文件
    print(f"\n{'─' * 60}")
    print(f"  {yaml_path.name}")
    print(f"{'─' * 60}")

    try:
        content = yaml_path.read_text(encoding="utf-8")
        preview = content[:1500]
        for line in preview.splitlines():
            print(f"  | {line}")
        if len(content) > 1500:
            print(f"  | ... (共 {len(content)} 字符)")
    except Exception as e:
        print(f"  [错误] 无法读取: {e}")
        return False, ""

    # 文件预检
    preflight_context = scan_instruction_deliverables(yaml_path)

    if preflight_context:
        print(f"\n{'─' * 60}")
        print("  交付物预检")
        print(f"{'─' * 60}")
        for line in preflight_context.splitlines():
            print(f"  {line}")

    print(f"{'─' * 60}")
    print("  Enter 确认执行 / [n] 重选")
    print(f"{'─' * 60}")

    try:
        choice = input("  > ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        return False, ""

    if choice == "n":
        return False, ""

    return True, preflight_context


# ═══════════════════════════════════════════════════════════════
# 执行框架
# ═══════════════════════════════════════════════════════════════

class ExecutionFramework(Protocol):
    """执行框架接口"""
    def run(self, yaml_path: Path, project_name: str, preflight_context: str) -> dict | None: ...
    def resume(self, checkpoint_path: str) -> dict | None: ...


class HarnessFramework:
    name = "harness"
    label = "Harness — 状态机编排 + 程序化 QA + DAG 调度"

    def run(self, yaml_path: Path, project_name: str, preflight_context: str = "") -> dict | None:
        from crewai_workflow.harness import Harness
        harness = Harness(
            instruction_path=str(yaml_path),
            project_name=project_name,
            preflight_context=preflight_context,
        )
        return harness.run()

    def resume(self, checkpoint_path: str) -> dict | None:
        from crewai_workflow.harness import Harness
        return Harness.resume(checkpoint_path)


FRAMEWORKS: dict[str, ExecutionFramework] = {
    "harness": HarnessFramework(),
}

DEFAULT_FRAMEWORK = "harness"


# ═══════════════════════════════════════════════════════════════
# 执行入口
# ═══════════════════════════════════════════════════════════════

def _execute(framework: ExecutionFramework, yaml_path: Path, preflight_context: str = "") -> dict | None:
    project_name = yaml_path.stem
    fw_label = getattr(framework, "label", framework.name)

    print(f"\n{'=' * 60}")
    print(f"  执行启动")
    print(f"{'=' * 60}")
    print(f"  项目名称: {project_name}")
    print(f"  指令文件: {yaml_path}")
    print(f"  执行框架: {fw_label}")
    print(f"{'=' * 60}\n")

    log_path = _setup_logging()
    _init_permissions()

    try:
        result = framework.run(yaml_path, project_name, preflight_context)
        state = result.get("state", "?") if result else "ERROR"
        proj_dir = result.get("project_dir", "?") if result else "?"
        print(f"\n[完成] 最终状态: {state}")
        print(f"[完成] 项目目录: {proj_dir}")
        print(f"[完成] 完整日志: {log_path}\n")
        return result
    except Exception as e:
        print(f"\n[ERROR] {e}")
        print(f"[ERROR] 完整日志: {log_path}\n")
        return None


def _do_resume(framework: ExecutionFramework, checkpoint_path: str) -> dict | None:
    cp = Path(checkpoint_path)
    if not cp.exists():
        print(f"  [错误] 检查点不存在: {checkpoint_path}\n")
        return None

    log_path = _setup_logging()
    _init_permissions()

    try:
        result = framework.resume(str(cp))
        print(f"\n[完成] 最终状态: {result.get('state', '?')}")
        print(f"[完成] 完整日志: {log_path}\n")
        return result
    except Exception as e:
        print(f"\n[ERROR] {e}")
        print(f"[ERROR] 完整日志: {log_path}\n")
        return None


# ═══════════════════════════════════════════════════════════════
# 主循环
# ═══════════════════════════════════════════════════════════════

def _interactive_menu():
    current_fw_key = DEFAULT_FRAMEWORK

    # Step 1: MCP 全量扫描
    if not _run_mcp_scan():
        print("  退出。\n")
        return

    while True:
        fw = FRAMEWORKS[current_fw_key]
        total = _count_yamls(INSTRUCTIONS_DIR)

        print(f"\n{'=' * 60}")
        print(f"  CrewAI Workflow")
        print(f"  框架: {fw.label}    指令: {total} 个")
        print(f"{'=' * 60}")

        # Step 2: 浏览 & 选择指令文件
        selected = _browse_and_select()

        if selected is None:
            print("  退出。\n")
            return

        if isinstance(selected, str):
            if selected.startswith("__RESUME__:"):
                cp = selected[len("__RESUME__:"):]
                _do_resume(fw, cp)
                _pause()
            elif selected.startswith("__PATH__:"):
                raw = selected[len("__PATH__:"):]
                p = Path(raw)
                if p.exists():
                    confirmed, preflight_ctx = _file_preflight_and_confirm(p)
                    if confirmed:
                        _execute(fw, p, preflight_ctx)
                        _pause()
                else:
                    print(f"  [错误] 文件不存在: {raw}")
            continue

        # Step 3: 文件预检 + 确认
        confirmed, preflight_ctx = _file_preflight_and_confirm(selected)
        if confirmed:
            # Step 4: 执行
            _execute(fw, selected, preflight_ctx)
            _pause()


def _pause():
    try:
        input("  按 Enter 继续...")
    except (EOFError, KeyboardInterrupt):
        pass


if __name__ == "__main__":
    _interactive_menu()
