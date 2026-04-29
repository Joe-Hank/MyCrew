"""
运行历史摘要提取器
==================

从最近一次 run log 中提取结构化摘要，供 PM 在规划阶段参考。
同时读取 manual_notes.md（用户手动记录的修复内容）。

输出格式为纯文本，直接注入到 task 的 {previous_run_summary} 模板变量。
"""

import re
from pathlib import Path
from datetime import datetime

LOG_DIR = Path("output/logs")
MANUAL_NOTES_PATH = LOG_DIR / "manual_notes.md"

_ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")
_BOX_CHAR_RE = re.compile(r"[│╭╮╰╯─╌┊]+\s*$")


def _strip_ansi(text: str) -> str:
    text = _ANSI_RE.sub("", text)
    text = _BOX_CHAR_RE.sub("", text)
    return text


def _find_latest_log() -> Path | None:
    logs = sorted(LOG_DIR.glob("run_*.log"), key=lambda p: p.stat().st_mtime, reverse=True)
    return logs[0] if logs else None


def _extract_phases(lines: list[str]) -> list[dict]:
    """识别每个阶段的开始标记和结果"""
    phases = []
    phase_pattern = re.compile(r">>> \[NPC Dialogue\] (.+?) <<<")
    pm_report_pattern = re.compile(r"\[PM 报告\] (.+?) \((.+?)\)")
    error_pattern = re.compile(r"执行出错|错误信息：(.+)")
    fail_pattern = re.compile(r"编译状态.*?FAIL|确认判定：\s*FAIL|整体判定.*?FAIL")
    pass_pattern = re.compile(r"确认判定：\s*PASS|整体判定.*?PASS")

    current_phase = None

    for i, line in enumerate(lines):
        clean = _strip_ansi(line).strip()

        m = phase_pattern.search(clean)
        if m:
            if current_phase:
                phases.append(current_phase)
            current_phase = {
                "name": m.group(1),
                "line": i + 1,
                "status": "started",
                "errors": [],
                "notes": [],
            }
            continue

        if not current_phase:
            continue

        m = pm_report_pattern.search(clean)
        if m:
            current_phase["status"] = "completed"
            current_phase["notes"].append(m.group(1))

        m = error_pattern.search(clean)
        if m:
            current_phase["status"] = "error"
            err_msg = m.group(1) if m.group(1) else ""
            if err_msg:
                current_phase["errors"].append(err_msg)

        if fail_pattern.search(clean):
            current_phase["status"] = "FAIL"

        if pass_pattern.search(clean) and current_phase["status"] != "error":
            current_phase["status"] = "PASS"

    if current_phase:
        phases.append(current_phase)

    return phases


def _extract_qa_issues(lines: list[str]) -> list[str]:
    """提取 QA 报告中的具体问题"""
    issues = []
    in_qa_section = False
    issue_pattern = re.compile(r"问题摘要[：:](.+)")
    fix_pattern = re.compile(r"修复要求[：:](.+)")

    for line in lines:
        clean = _strip_ansi(line).strip()

        if "QA" in clean and ("调控报告" in clean or "测试报告" in clean):
            in_qa_section = True
            continue

        if not in_qa_section:
            continue

        m = issue_pattern.search(clean)
        if m:
            issues.append(f"问题: {m.group(1).strip()}")

        m = fix_pattern.search(clean)
        if m:
            issues.append(f"修复要求: {m.group(1).strip()}")

    return issues


def _extract_final_error(lines: list[str]) -> str | None:
    """提取最终致命错误"""
    for line in reversed(lines):
        clean = _strip_ansi(line).strip()
        if "错误信息：" in clean:
            return clean.split("错误信息：", 1)[1].strip()
        if "Error details:" in clean:
            return clean.split("Error details:", 1)[1].strip()
    return None


def get_latest_run_summary() -> str:
    """生成最近一次运行的结构化摘要文本"""
    log_path = _find_latest_log()
    if not log_path:
        return "（无历史运行记录）"

    lines = log_path.read_text(encoding="utf-8", errors="replace").splitlines()
    timestamp_str = log_path.stem.replace("run_", "")
    try:
        ts = datetime.strptime(timestamp_str, "%Y%m%d_%H%M%S")
        time_label = ts.strftime("%Y-%m-%d %H:%M:%S")
    except ValueError:
        time_label = timestamp_str

    phases = _extract_phases(lines)
    qa_issues = _extract_qa_issues(lines)
    final_error = _extract_final_error(lines)

    parts = [
        f"═══ 上次运行摘要（{time_label}） ═══",
        f"日志文件：{log_path.name}",
        "",
        "阶段执行状态：",
    ]

    for p in phases:
        status_icon = {
            "completed": "✓",
            "PASS": "✓",
            "FAIL": "✗",
            "error": "✗",
            "started": "?",
        }.get(p["status"], "?")
        parts.append(f"  {status_icon} {p['name']} — {p['status']}")
        for note in p["notes"]:
            parts.append(f"    {note}")
        for err in p["errors"]:
            parts.append(f"    错误: {err}")

    if qa_issues:
        parts.append("")
        parts.append("QA 发现的问题：")
        for issue in qa_issues:
            parts.append(f"  - {issue}")

    if final_error:
        parts.append("")
        parts.append(f"最终错误：{final_error}")

    # 读取手动修复笔记
    manual_notes = _read_manual_notes()
    if manual_notes:
        parts.append("")
        parts.append("═══ 人工修复记录 ═══")
        parts.append(manual_notes)

    parts.append("═══════════════════════════════════════")

    return "\n".join(parts)


def _read_manual_notes() -> str:
    """读取用户手动记录的修复笔记"""
    if not MANUAL_NOTES_PATH.exists():
        return ""
    content = MANUAL_NOTES_PATH.read_text(encoding="utf-8").strip()
    if not content or content == _MANUAL_NOTES_TEMPLATE.strip():
        return ""
    return content


_MANUAL_NOTES_TEMPLATE = """\
# 手动修复记录

在此记录你在两次运行之间手动做的修复。
PM 在下次规划时会读取此文件，据此跳过已修复的问题。

格式建议：
- 【已修复】问题描述 → 修复方式
- 【待验证】问题描述 → 需要 QA 重新测试

---

"""


def ensure_manual_notes_file():
    """确保 manual_notes.md 存在（不覆盖已有内容）"""
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    if not MANUAL_NOTES_PATH.exists():
        MANUAL_NOTES_PATH.write_text(_MANUAL_NOTES_TEMPLATE, encoding="utf-8")


if __name__ == "__main__":
    ensure_manual_notes_file()
    print(get_latest_run_summary())
