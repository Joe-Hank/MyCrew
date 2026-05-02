"""
文档浏览服务

遍历项目输出目录, 构建文件树, 读取文件内容, 全文搜索
"""
from __future__ import annotations

import logging
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# 支持预览的文件扩展名
TEXT_EXTENSIONS = {
    ".md", ".txt", ".yaml", ".yml", ".json", ".py", ".js", ".ts",
    ".tsx", ".jsx", ".css", ".html", ".toml", ".cfg", ".ini", ".log",
    ".sh", ".bat", ".rs", ".sql",
}

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".ico"}

# 搜索时忽略的目录
IGNORE_DIRS = {"__pycache__", ".git", "node_modules", ".venv", "venv", ".mypy_cache"}

MAX_FILE_SIZE = 5 * 1024 * 1024  # 5MB 读取上限
MAX_SEARCH_RESULTS = 100


class DocumentService:
    def __init__(self, base_paths: list[str] | None = None):
        self._base_paths = [Path(p) for p in (base_paths or [])]

    # ------------------------------------------------------------------
    # 公开接口
    # ------------------------------------------------------------------

    async def get_tree(
        self, root: str | None = None, category: str | None = None
    ) -> list[dict[str, Any]]:
        """获取文件目录树"""
        if root:
            target = Path(root)
            if not target.exists():
                return []
            return [self._build_node(target, depth=3)]

        trees: list[dict[str, Any]] = []
        for base in self._base_paths:
            if base.exists():
                trees.append(self._build_node(base, depth=3))

        if category:
            trees = self._filter_by_category(trees, category)

        return trees

    async def get_content(self, path: str) -> str:
        """读取文件内容"""
        file_path = Path(path)

        # 安全检查: 不允许路径遍历
        try:
            resolved = file_path.resolve()
            allowed = any(
                str(resolved).startswith(str(bp.resolve()))
                for bp in self._base_paths
            )
            if not allowed and not file_path.is_absolute():
                # 尝试在 base_paths 下查找
                for bp in self._base_paths:
                    candidate = bp / path
                    if candidate.exists():
                        file_path = candidate
                        break
                else:
                    raise PermissionError(f"Path not in allowed directories: {path}")
        except Exception as e:
            raise PermissionError(f"Invalid path: {path}") from e

        if not file_path.exists():
            raise FileNotFoundError(f"File not found: {path}")

        if file_path.stat().st_size > MAX_FILE_SIZE:
            raise ValueError(f"File too large (>{MAX_FILE_SIZE // 1024 // 1024}MB): {path}")

        ext = file_path.suffix.lower()
        if ext in TEXT_EXTENSIONS:
            return file_path.read_text(encoding="utf-8", errors="replace")
        elif ext in IMAGE_EXTENSIONS:
            return f"[image:{ext}] {file_path.name}"
        else:
            return f"[binary] {file_path.name} ({file_path.stat().st_size} bytes)"

    async def search(self, query: str) -> list[dict[str, Any]]:
        """全文搜索"""
        if not query or len(query) < 2:
            return []

        results: list[dict[str, Any]] = []
        query_lower = query.lower()

        for base in self._base_paths:
            if not base.exists():
                continue
            self._search_dir(base, query_lower, results)
            if len(results) >= MAX_SEARCH_RESULTS:
                break

        return results[:MAX_SEARCH_RESULTS]

    # ------------------------------------------------------------------
    # 内部
    # ------------------------------------------------------------------

    def _build_node(self, path: Path, depth: int = 3) -> dict[str, Any]:
        """递归构建文件树节点"""
        stat = path.stat()
        node: dict[str, Any] = {
            "name": path.name,
            "path": str(path),
            "type": "dir" if path.is_dir() else "file",
            "modified": datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).isoformat(),
            "size": stat.st_size,
        }

        if path.is_file():
            node["ext"] = path.suffix.lower() or None
        elif path.is_dir() and depth > 0:
            children: list[dict[str, Any]] = []
            try:
                for child in sorted(path.iterdir(), key=lambda p: (p.is_file(), p.name.lower())):
                    if child.name in IGNORE_DIRS or child.name.startswith("."):
                        continue
                    children.append(self._build_node(child, depth - 1))
            except PermissionError:
                pass
            node["children"] = children

        return node

    def _filter_by_category(
        self, trees: list[dict[str, Any]], category: str
    ) -> list[dict[str, Any]]:
        """按类别筛选文件"""
        category_map = {
            "log": {".log"},
            "qa": {".md"},  # QA 报告通常是 markdown
            "prd": {".md", ".txt"},
            "config": {".yaml", ".yml", ".json", ".toml"},
        }
        exts = category_map.get(category, set())
        if not exts:
            return trees

        def filter_node(node: dict[str, Any]) -> dict[str, Any] | None:
            if node["type"] == "file":
                if node.get("ext") in exts:
                    return node
                return None
            # 目录: 递归过滤子节点
            children = node.get("children", [])
            filtered = [c for c in (filter_node(ch) for ch in children) if c is not None]
            if filtered:
                return {**node, "children": filtered}
            return None

        return [n for n in (filter_node(t) for t in trees) if n is not None]

    def _search_dir(
        self, directory: Path, query: str, results: list[dict[str, Any]]
    ) -> None:
        """递归搜索目录"""
        try:
            for entry in directory.iterdir():
                if len(results) >= MAX_SEARCH_RESULTS:
                    return
                if entry.name in IGNORE_DIRS or entry.name.startswith("."):
                    continue
                if entry.is_dir():
                    self._search_dir(entry, query, results)
                elif entry.is_file() and entry.suffix.lower() in TEXT_EXTENSIONS:
                    self._search_file(entry, query, results)
        except PermissionError:
            pass

    def _search_file(
        self, file_path: Path, query: str, results: list[dict[str, Any]]
    ) -> None:
        """搜索单个文件"""
        if file_path.stat().st_size > MAX_FILE_SIZE:
            return
        try:
            content = file_path.read_text(encoding="utf-8", errors="replace")
            for i, line in enumerate(content.splitlines(), 1):
                if query in line.lower():
                    results.append({
                        "file": str(file_path),
                        "line": i,
                        "text": line.strip()[:200],
                    })
                    if len(results) >= MAX_SEARCH_RESULTS:
                        return
        except Exception:
            pass
