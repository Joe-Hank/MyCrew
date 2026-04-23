"""
Unity 项目文件操作工具
=====================

为 CrewAI Agent 提供对 Unity 项目目录的增删改查能力。
所有操作经过 PermissionManager 权限校验和审计。
"""

import os
from pathlib import Path
from typing import Type

from crewai.tools import BaseTool
from pydantic import BaseModel, Field

from crewai_workflow.permissions import OpType, PermissionManager


class FileReadInput(BaseModel):
    path: str = Field(..., description="要读取的文件路径（相对于 Unity 项目根目录或绝对路径）")


class FileWriteInput(BaseModel):
    path: str = Field(..., description="要写入的文件路径")
    content: str = Field(..., description="文件内容")


class FileDeleteInput(BaseModel):
    path: str = Field(..., description="要删除的文件路径")


class FileListInput(BaseModel):
    path: str = Field(..., description="要列出内容的目录路径")
    pattern: str = Field(default="*", description="文件匹配模式，如 *.cs、*.unity")


class _BaseUnityTool(BaseTool):
    """基础工具类，提供路径解析和权限检查。"""
    project_root: str = ""

    def _resolve(self, path: str) -> str:
        p = Path(path)
        if not p.is_absolute():
            p = Path(self.project_root) / p
        return str(p.resolve())

    def _check(self, op: OpType, path: str) -> tuple[bool, str]:
        pm = PermissionManager.get()
        resolved = self._resolve(path)
        if not pm.check(op, resolved, agent=self.name):
            return False, f"⛔ Permission denied: {op.value} on {resolved}"
        return True, resolved


class UnityFileReadTool(_BaseUnityTool):
    name: str = "unity_read_file"
    description: str = "读取 Unity 项目中的文件内容"
    args_schema: Type[BaseModel] = FileReadInput

    def _run(self, path: str) -> str:
        ok, resolved = self._check(OpType.READ, path)
        if not ok:
            return resolved
        try:
            return Path(resolved).read_text(encoding="utf-8")
        except FileNotFoundError:
            return f"File not found: {resolved}"
        except UnicodeDecodeError:
            return f"Binary file, cannot display: {resolved}"


class UnityFileWriteTool(_BaseUnityTool):
    name: str = "unity_write_file"
    description: str = "在 Unity 项目中创建或修改文件（高危文件需要用户确认）"
    args_schema: Type[BaseModel] = FileWriteInput

    def _run(self, path: str, content: str) -> str:
        resolved_path = self._resolve(path)
        op = OpType.MODIFY if Path(resolved_path).exists() else OpType.CREATE
        ok, result = self._check(op, path)
        if not ok:
            return result
        Path(resolved_path).parent.mkdir(parents=True, exist_ok=True)
        Path(resolved_path).write_text(content, encoding="utf-8")
        return f"✅ File written: {resolved_path}"


class UnityFileDeleteTool(_BaseUnityTool):
    name: str = "unity_delete_file"
    description: str = "删除 Unity 项目中的文件（高危操作，需要用户确认）"
    args_schema: Type[BaseModel] = FileDeleteInput

    def _run(self, path: str) -> str:
        ok, resolved = self._check(OpType.DELETE, path)
        if not ok:
            return resolved
        p = Path(resolved)
        if not p.exists():
            return f"File not found: {resolved}"
        p.unlink()
        return f"✅ File deleted: {resolved}"


class UnityFileListTool(_BaseUnityTool):
    name: str = "unity_list_files"
    description: str = "列出 Unity 项目目录中的文件"
    args_schema: Type[BaseModel] = FileListInput

    def _run(self, path: str, pattern: str = "*") -> str:
        ok, resolved = self._check(OpType.READ, path)
        if not ok:
            return resolved
        p = Path(resolved)
        if not p.is_dir():
            return f"Not a directory: {resolved}"
        files = sorted(p.glob(pattern))[:100]
        if not files:
            return f"No files matching '{pattern}' in {resolved}"
        lines = [f"{'[D]' if f.is_dir() else '[F]'} {f.name}" for f in files]
        return f"📁 {resolved} ({len(files)} items):\n" + "\n".join(lines)
