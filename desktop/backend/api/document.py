"""
文档 API

GET /api/docs/tree              — 文档目录树
GET /api/docs/content?path=...  — 文件内容
GET /api/docs/search?q=...      — 全文搜索
"""
from __future__ import annotations

from fastapi import APIRouter, Query
from models.schemas import ApiResponse

router = APIRouter(tags=["document"])

_doc_svc = None


def init_document_api(doc_svc):
    global _doc_svc
    _doc_svc = doc_svc


@router.get("/docs/tree")
async def doc_tree(
    root: str | None = Query(None),
    category: str | None = Query(None),
    extensions: str | None = Query(None),
    depth: int = Query(4, ge=1, le=10),
) -> ApiResponse:
    if not _doc_svc:
        return ApiResponse.fail("Service not initialized")
    tree = await _doc_svc.get_tree(root=root, category=category, extensions=extensions, depth=depth)
    return ApiResponse.success(tree)


@router.get("/docs/content")
async def doc_content(path: str = Query(...)) -> ApiResponse:
    if not _doc_svc:
        return ApiResponse.fail("Service not initialized")
    try:
        content = await _doc_svc.get_content(path)
        return ApiResponse.success({"content": content})
    except FileNotFoundError as e:
        return ApiResponse.fail(str(e))
    except PermissionError as e:
        return ApiResponse.fail(str(e))
    except ValueError as e:
        return ApiResponse.fail(str(e))


@router.get("/docs/search")
async def doc_search(q: str = Query(..., min_length=2)) -> ApiResponse:
    if not _doc_svc:
        return ApiResponse.fail("Service not initialized")
    results = await _doc_svc.search(q)
    return ApiResponse.success(results)


@router.get("/docs/pick-file")
async def pick_file(
    title: str = Query("选择文件"),
    filetypes: str = Query("yaml,yml"),
) -> ApiResponse:
    """
    打开系统原生文件选择对话框，返回用户选择的文件路径。
    filetypes: 逗号分隔的扩展名列表，如 "yaml,yml"
    """
    import asyncio

    loop = asyncio.get_event_loop()

    def _open_dialog():
        try:
            import tkinter as tk
            from tkinter import filedialog

            root = tk.Tk()
            root.withdraw()
            root.attributes("-topmost", True)
            root.update()

            # 构建文件类型过滤器
            exts = [e.strip() for e in filetypes.split(",") if e.strip()]
            ft = []
            if exts:
                patterns = " ".join(f"*.{e}" for e in exts)
                ft.append((f"文件 ({patterns})", patterns))
            ft.append(("所有文件", "*.*"))

            path = filedialog.askopenfilename(
                title=title,
                filetypes=ft,
                parent=root,
            )
            root.destroy()
            return path if path else None
        except Exception as e:
            return None

    selected = await loop.run_in_executor(None, _open_dialog)
    if selected:
        return ApiResponse.success({"path": selected})
    else:
        return ApiResponse.fail("用户取消选择")
