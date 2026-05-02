"""
Token 计数工具

用于上下文压缩服务判断何时触发压缩。

策略:
  - 优先使用 tiktoken (OpenAI tokenizer, 精确)
  - 回退到字符数估算 (1 token ≈ 4 chars 英文 / 2 chars 中文)

接口:
  count_tokens(text: str, model: str = "cl100k_base") -> int
  estimate_tokens(text: str) -> int   # 快速估算, 无外部依赖
"""
from __future__ import annotations


def count_tokens(text: str, model: str = "cl100k_base") -> int:
    try:
        import tiktoken
        enc = tiktoken.get_encoding(model)
        return len(enc.encode(text))
    except ImportError:
        return estimate_tokens(text)


def estimate_tokens(text: str) -> int:
    chinese_chars = sum(1 for c in text if '一' <= c <= '鿿')
    other_chars = len(text) - chinese_chars
    return chinese_chars + other_chars // 4
