#!/usr/bin/env python
"""
CrewAI Workflow — 入口模块
=========================

通用执行框架入口：
  1. 扫描 config/instructions/ 下的指令文件
  2. 用户浏览文件夹 → 选择 YAML 指令文件
  3. 以当前执行框架运行（默认 Harness）
  4. /method 切换执行框架（在选择文件前输入）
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


def _init_permissions(flow_name: str = "simple") -> PermissionManager:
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


# ═══════════════════════════════════════════════════════════════
# 执行框架注册
# ═══════════════════════════════════════════════════════════════

class ExecutionFramework(Protocol):
    """执行框架接口"""
    def run(self, yaml_path: Path, project_name: str) -> dict | None: ...
    def resume(self, checkpoint_path: str) -> dict | None: ...


class HarnessFramework:
    name = "harness"
    label = "Harness — 状态机编排 + 程序化 QA + DAG 调度"

    def run(self, yaml_path: Path, project_name: str) -> dict | None:
        from crewai_workflow.harness import Harness
        harness = Harness(
            instruction_path=str(yaml_path),
            project_name=project_name,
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
# 指令文件扫描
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


# ═══════════════════════════════════════════════════════════════
# 执行入口
# ═══════════════════════════════════════════════════════════════

def _execute(framework: ExecutionFramework, yaml_path: Path) -> dict | None:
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
        result = framework.run(yaml_path, project_name)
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

    while True:
        fw = FRAMEWORKS[current_fw_key]
        total = _count_yamls(INSTRUCTIONS_DIR)

        print(f"\n{'=' * 60}")
        print(f"  CrewAI Workflow")
        print(f"  框架: {fw.label}    指令: {total} 个")
        print(f"{'=' * 60}")

        # 直接进入文件浏览
        selected = _browse_and_select()

        if selected is None:
            # 用户在浏览器中退出
            print("  退出。\n")
            return

        if isinstance(selected, str):
            # 命令返回
            if selected == "__METHOD__":
                current_fw_key = _switch_framework(current_fw_key)
            elif selected.startswith("__RESUME__:"):
                cp = selected[len("__RESUME__:"):]
                _do_resume(fw, cp)
                _pause()
            elif selected.startswith("__PATH__:"):
                raw = selected[len("__PATH__:"):]
                p = Path(raw)
                if p.exists():
                    _execute(fw, p)
                    _pause()
                else:
                    print(f"  [错误] 文件不存在: {raw}")
            continue

        # 选中了 yaml 文件 → 预览 → 执行
        if _preview_and_confirm(selected):
            _execute(fw, selected)
            _pause()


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
        hints.append("[/method]切换框架")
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
        if choice == "/method":
            return "__METHOD__"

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


def _preview_and_confirm(yaml_path: Path) -> bool:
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
        return False

    print(f"{'─' * 60}")
    print("  Enter 确认执行 / [n] 重选")
    print(f"{'─' * 60}")

    try:
        choice = input("  > ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        return False

    return choice != "n"


def _switch_framework(current: str) -> str:
    print(f"\n{'─' * 60}")
    print("  执行框架选择")
    print(f"{'─' * 60}")

    keys = list(FRAMEWORKS.keys())
    for i, key in enumerate(keys, 1):
        fw = FRAMEWORKS[key]
        marker = " [当前]" if key == current else ""
        print(f"  {i}. {fw.label}{marker}")

    print(f"\n  [Enter] 保持当前")
    print(f"{'─' * 60}")

    try:
        choice = input("  > ").strip()
    except (EOFError, KeyboardInterrupt):
        return current

    if not choice:
        return current

    try:
        idx = int(choice)
        if 1 <= idx <= len(keys):
            selected = keys[idx - 1]
            print(f"  已切换到: {FRAMEWORKS[selected].label}")
            return selected
    except ValueError:
        pass

    print("  无效输入，保持当前框架")
    return current


def _pause():
    try:
        input("  按 Enter 继续...")
    except (EOFError, KeyboardInterrupt):
        pass


if __name__ == "__main__":
    _interactive_menu()
