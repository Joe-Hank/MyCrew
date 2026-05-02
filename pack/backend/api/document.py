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
) -> ApiResponse:
    if not _doc_svc:
        return ApiResponse.fail("Service not initialized")
    tree = await _doc_svc.get_tree(root=root, category=category)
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
