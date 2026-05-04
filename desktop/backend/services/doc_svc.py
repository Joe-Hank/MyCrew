"""
文档浏览服务 — 全系统文件浏览器

功能:
  - 默认索引项目根目录
  - 支持浏览任意路径 (全系统文件读取器)
  - 按扩展名过滤
  - 全文搜索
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
    ".sh", ".bat", ".rs", ".sql", ".env", ".gitignore", ".editorconfig",
}

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".ico"}

# 搜索时忽略的目录
IGNORE_DIRS = {"__pycache__", ".git", "node_modules", ".venv", "venv", ".mypy_cache", ".tox", "dist", "build"}

MAX_FILE_SIZE = 5 * 1024 * 1024  # 5MB 读取上限
MAX_SEARCH_RESULTS = 100


class DocumentService:
    def __init__(self, base_paths: list[str] | None = None, default_root: str | None = None):
        self._base_paths = [Path(p) for p in (base_paths or [])]
        # 默认根目录 (项目根)
        self._default_root = Path(default_root) if default_root else (
            self._base_paths[0].parent if self._base_paths else Path.cwd()
        )

    # ------------------------------------------------------------------
    # 公开接口
    # ------------------------------------------------------------------

    async def get_tree(
        self,
        root: str | None = None,
        category: str | None = None,
        extensions: str | None = None,
        depth: int = 4,
    ) -> list[dict[str, Any]]:
        """
        获取文件目录树

        参数:
          root: 指定根路径, 为空则使用默认根目录
          category: 按类别过滤 (log/qa/prd/config)
          extensions: 逗号分隔的扩展名过滤 (如 "yaml,yml")
          depth: 递归深度
        """
        if root:
            target = Path(root)
        else:
            target = self._default_root

        if not target.exists():
            return []

        tree = [self._build_node(target, depth=depth)]

        if category:
            tree = self._filter_by_category(tree, category)

        if extensions:
            ext_set = {"." + e.strip().lstrip(".") for e in extensions.split(",")}
            tree = self._filter_by_extensions(tree, ext_set)

        return tree

    async def get_content(self, path: str) -> str:
        """读取文件内容 — 支持任意路径"""
        file_path = Path(path)

        # 尝试解析路径
        if not file_path.is_absolute():
            # 相对路径: 在默认根目录和 base_paths 下查找
            for base in [self._default_root] + self._base_paths:
                candidate = base / path
                if candidate.exists():
                    file_path = candidate
                    break

        resolved = file_path.resolve()

        if not resolved.exists():
            raise FileNotFoundError(f"File not found: {path}")

        if resolved.is_dir():
            raise ValueError(f"Path is a directory: {path}")

        if resolved.stat().st_size > MAX_FILE_SIZE:
            raise ValueError(f"File too large (>{MAX_FILE_SIZE // 1024 // 1024}MB): {path}")

        ext = resolved.suffix.lower()
        if ext in TEXT_EXTENSIONS or ext == "":
            # 无扩展名的文件也尝试读取为文本
            try:
                return resolved.read_text(encoding="utf-8", errors="replace")
            except Exception:
                return f"[binary] {resolved.name} ({resolved.stat().st_size} bytes)"
        elif ext in IMAGE_EXTENSIONS:
            return f"[image:{ext}] {resolved.name}"
        else:
            # 尝试作为文本读取
            try:
                content = resolved.read_text(encoding="utf-8", errors="replace")
                # 如果包含太多不可打印字符, 视为二进制
                non_printable = sum(1 for c in content[:1000] if not c.isprintable() and c not in "\n\r\t")
                if non_printable > 50:
                    return f"[binary] {resolved.name} ({resolved.stat().st_size} bytes)"
                return content
            except Exception:
                return f"[binary] {resolved.name} ({resolved.stat().st_size} bytes)"

    async def search(self, query: str, root: str | None = None) -> list[dict[str, Any]]:
        """全文搜索"""
        if not query or len(query) < 2:
            return []

        results: list[dict[str, Any]] = []
        query_lower = query.lower()

        search_roots = [Path(root)] if root else [self._default_root] + self._base_paths

        for base in search_roots:
            if not base.exists():
                continue
            self._search_dir(base, query_lower, results)
            if len(results) >= MAX_SEARCH_RESULTS:
                break

        return results[:MAX_SEARCH_RESULTS]

    # ------------------------------------------------------------------
    # 内部
    # ------------------------------------------------------------------

    def _build_node(self, path: Path, depth: int = 4) -> dict[str, Any]:
        """递归构建文件树节点"""
        try:
            stat = path.stat()
        except (PermissionError, OSError):
            return {
                "name": path.name,
                "path": str(path),
                "is_dir": path.is_dir(),
                "type": "dir" if path.is_dir() else "file",
            }

        node: dict[str, Any] = {
            "name": path.name or str(path),  # 根目录可能 name 为空
            "path": str(path),
            "is_dir": path.is_dir(),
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
            "logs": {".log"},
            "qa": {".md"},
            "prd": {".md", ".txt"},
            "config": {".yaml", ".yml", ".json", ".toml"},
            "agent_output": {".md", ".txt", ".json"},
        }
        exts = category_map.get(category, set())
        if not exts:
            return trees
        return self._filter_by_extensions(trees, exts)

    def _filter_by_extensions(
        self, trees: list[dict[str, Any]], exts: set[str]
    ) -> list[dict[str, Any]]:
        """按扩展名过滤文件树"""
        def filter_node(node: dict[str, Any]) -> dict[str, Any] | None:
            if node.get("type") == "file" or (not node.get("is_dir", True)):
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
