"""自定义 Web 搜索工具示例。"""

from typing import Type

from crewai.tools import BaseTool
from pydantic import BaseModel, Field


class WebSearchInput(BaseModel):
    """Web 搜索工具的输入 schema。"""

    query: str = Field(..., description="The search query string.")


class WebSearchTool(BaseTool):
    """Web 搜索工具（stub 实现）。

    当前为模拟实现，返回占位结果。
    接入真实搜索 API 时，替换 _run 方法即可。

    接入示例：
        - SerperDevTool: pip install crewai[tools]，设置 SERPER_API_KEY
        - SerpAPI: pip install google-search-results，设置 SERPAPI_API_KEY
        - Tavily: pip install tavily-python，设置 TAVILY_API_KEY
    """

    name: str = "web_search"
    description: str = "Search the web for information on a given query."
    args_schema: Type[BaseModel] = WebSearchInput

    def _run(self, query: str) -> str:
        # TODO: 替换为真实搜索 API 调用
        return (
            f"[Stub] Search results for: '{query}'\n"
            f"1. Result about {query} from source A\n"
            f"2. Analysis of {query} from source B\n"
            f"3. Expert opinion on {query} from source C\n"
            f"\nNote: This is a stub. Replace with a real search API."
        )
