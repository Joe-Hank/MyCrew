"""
自定义 Web 搜索工具示例
======================

本文件演示如何为 CrewAI Agent 创建自定义工具。

CrewAI 工具需要继承 BaseTool 并实现：
  1. name        — 工具名称（Agent 用来识别和调用）
  2. description — 工具描述（Agent 据此判断何时使用该工具）
  3. args_schema — Pydantic Model，定义输入参数的结构
  4. _run()      — 实际执行逻辑

当前为 stub（桩）实现，返回模拟数据。
接入真实搜索 API 时，只需替换 _run() 方法体即可。
"""

from typing import Type

from crewai.tools import BaseTool
from pydantic import BaseModel, Field


# ── 输入参数定义 ────────────────────────────────────────────
class WebSearchInput(BaseModel):
    """Web 搜索工具的输入 schema，定义 Agent 调用时需传入的参数。"""

    query: str = Field(
        ...,
        description="搜索关键词或查询语句",
    )


# ── 工具实现 ────────────────────────────────────────────────
class WebSearchTool(BaseTool):
    """
    Web 搜索工具（当前为 stub 桩实现）。

    接入真实搜索 API 的几种方式：

    方式 1 — SerperDev（推荐，便宜好用）：
        pip install crewai[tools]
        设置环境变量 SERPER_API_KEY
        直接使用 crewai 内置的 SerperDevTool 即可

    方式 2 — SerpAPI：
        pip install google-search-results
        设置环境变量 SERPAPI_API_KEY

    方式 3 — Tavily（专为 AI Agent 设计的搜索 API）：
        pip install tavily-python
        设置环境变量 TAVILY_API_KEY
    """

    # ── 工具元数据（Agent 据此识别和选用工具） ──
    name: str = "web_search"
    description: str = "在互联网上搜索指定查询词的相关信息"
    args_schema: Type[BaseModel] = WebSearchInput

    def _run(self, query: str) -> str:
        """
        执行搜索并返回结果。

        TODO: 将下方的模拟数据替换为真实 API 调用，例如：
            import requests
            resp = requests.get(
                "https://google.serper.dev/search",
                headers={"X-API-KEY": os.getenv("SERPER_API_KEY")},
                params={"q": query},
            )
            return resp.json()
        """
        return (
            f"[Stub 模拟结果] 搜索词: '{query}'\n"
            f"  1. 来自来源 A 的关于 {query} 的结果\n"
            f"  2. 来自来源 B 的关于 {query} 的分析\n"
            f"  3. 来自来源 C 的关于 {query} 的专家观点\n"
            f"\n⚠ 这是桩实现，请接入真实搜索 API 后使用。"
        )
