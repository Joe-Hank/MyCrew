"""
Experience — Agent 经验积累系统
================================
每次 agent 完成任务后，将关键教训追加到 memory/{agent}.md。
下次同一 agent 执行时，按 tags 相关性筛选注入到 prompt 中。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from crewai_workflow.rule import format_experience_entry

MEMORY_DIR = Path(__file__).parent / "memory"

# 停用词 — 过于宽泛的词不作为 tag
_STOP_WORDS = {
    "the", "a", "an", "is", "are", "was", "were", "be", "been",
    "do", "does", "did", "will", "would", "could", "should", "can",
    "to", "of", "in", "on", "at", "by", "for", "with", "from",
    "and", "or", "not", "no", "but", "if", "then", "else",
    "this", "that", "it", "its", "my", "your", "our", "their",
    "all", "each", "every", "any", "some", "such", "so", "very",
    "的", "了", "是", "在", "和", "有", "不", "为", "与",
    "要", "会", "可以", "需要", "使用", "进行", "一个",
    "file", "files", "task", "agent", "create", "implement",
    "确保", "完成", "执行", "生成", "配置",
}

# 提取英文单词（至少 3 字符）和中文词组
_WORD_PATTERN = re.compile(r"[a-zA-Z_][a-zA-Z0-9_]{2,}|[一-鿿]{2,4}")


@dataclass
class ExperienceEntry:
    """单条经验记录"""
    date: str
    project_name: str
    task_id: str
    task_title: str
    tags: list[str]
    lessons: list[str]


class ExperienceStore:
    """
    Per-agent 经验存储

    - 存储格式：Markdown，每条以 ## 标题分隔
    - 读取时按 tags 与当前任务描述的匹配度排序，返回 top-N
    - 写入时自动从 task description 提取 tags
    """

    def __init__(self, max_entries_to_inject: int = 10):
        self._max_entries = max_entries_to_inject
        MEMORY_DIR.mkdir(parents=True, exist_ok=True)

    def read(
        self,
        agent_key: str,
        task_description: str = "",
        max_entries: int | None = None,
    ) -> str:
        """读取 agent 经验，按与当前任务的相关性排序"""
        path = MEMORY_DIR / f"{agent_key}.md"
        if not path.exists():
            return ""

        content = path.read_text(encoding="utf-8")
        entries = self._parse_entries(content)
        if not entries:
            return ""

        limit = max_entries or self._max_entries

        if not task_description:
            recent = entries[-limit:]
            return "\n".join(e["raw"] for e in recent)

        task_keywords = self._extract_keywords(task_description)
        if not task_keywords:
            recent = entries[-limit:]
            return "\n".join(e["raw"] for e in recent)

        scored = []
        for entry in entries:
            entry_tags = set(entry.get("tags", []))
            overlap = len(task_keywords & entry_tags)
            scored.append((overlap, entry))

        scored.sort(key=lambda x: x[0], reverse=True)
        top = [e["raw"] for _, e in scored[:limit] if _ > 0]

        if not top:
            recent = entries[-limit:]
            return "\n".join(e["raw"] for e in recent)

        return "\n".join(top)

    def append(
        self,
        agent_key: str,
        project_name: str,
        task_id: str,
        task_title: str,
        lessons: list[str],
        task_description: str = "",
        extra_tags: list[str] | None = None,
    ) -> None:
        """追加一条经验记录"""
        path = MEMORY_DIR / f"{agent_key}.md"
        if not path.exists():
            path.write_text(
                f"# {agent_key} 执行经验\n\n",
                encoding="utf-8",
            )

        tags = list(self._extract_keywords(
            f"{task_title} {task_description}"
        ))
        if extra_tags:
            tags.extend(extra_tags)
        tags = sorted(set(tags))[:15]

        entry_text = format_experience_entry(
            date=datetime.now().strftime("%Y-%m-%d"),
            project_name=project_name,
            task_id=task_id,
            task_title=task_title,
            tags=tags,
            lessons=lessons,
        )

        with open(path, "a", encoding="utf-8") as f:
            f.write(f"\n{entry_text}\n")

    def list_agents(self) -> list[str]:
        """列出所有有经验记录的 agent"""
        return [
            p.stem for p in MEMORY_DIR.glob("*.md")
            if p.stem != "__init__"
        ]

    # ── 内部方法 ────────────────────────────────────────

    @staticmethod
    def _parse_entries(content: str) -> list[dict]:
        """解析 markdown 文件为条目列表"""
        entries = []
        chunks = content.split("\n## ")
        for chunk in chunks[1:]:  # 跳过文件标题
            chunk = "## " + chunk
            tags: list[str] = []
            tag_match = re.search(r"\*\*Tags\*\*:\s*(.+)", chunk)
            if tag_match:
                tags = [
                    t.strip().lower()
                    for t in tag_match.group(1).split(",")
                    if t.strip()
                ]
            entries.append({"raw": chunk.strip(), "tags": tags})
        return entries

    @staticmethod
    def _extract_keywords(text: str) -> set[str]:
        """从文本中提取关键词作为 tags"""
        words = set()
        for match in _WORD_PATTERN.finditer(text):
            word = match.group().lower()
            if word not in _STOP_WORDS and len(word) >= 2:
                words.add(word)
        return words
