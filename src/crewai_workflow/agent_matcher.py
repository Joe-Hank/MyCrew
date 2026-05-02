"""
模糊匹配模块 — 标准化名称映射
==============================

统一的非 LLM 模糊匹配模块，用于将各种变体名称映射到标准值。
匹配优先级：精确匹配 → 别名表 → CamelCase 拆分 → 关键词提取 → 编辑距离兜底

所有需要"不标准输入 → 标准输出"的地方都可以复用此模块。
"""

from __future__ import annotations

import re
from difflib import SequenceMatcher
from dataclasses import dataclass, field
from typing import Optional


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#  Agent 标准名称与映射表
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

# 标准 agent 集合（唯一合法值）
STANDARD_AGENTS: frozenset = frozenset([
    "project_manager", "project_structure_manager",
    "system_designer", "level_designer", "narrative_designer",
    "technical_artist", "unity_developer", "qa_engineer",
    "art_director", "concept_artist", "comfyui_agent", "modeler_3d", "animator",
    "vfx_artist", "ui_ux_designer", "audio_designer",
])

# 别名映射表 — 精确匹配优先
# 格式: {变体: 标准值}
ALIAS_MAP: dict[str, str] = {
    # Blender → modeler_3d
    "blender_agent": "modeler_3d",
    "blenderagent": "modeler_3d",
    "blender_agent_3d": "modeler_3d",
    "blender": "modeler_3d",
    "3d_modeler": "modeler_3d",
    "3d_modeler_3d": "modeler_3d",
    "modeler3d": "modeler_3d",
    "3d_modeler": "modeler_3d",
    # ComfyUI
    "comfyui_artist": "concept_artist",
    "image_artist": "concept_artist",
    "comfyui": "comfyui_agent",
    "comfyuiagent": "comfyui_agent",
    "comfyui_agent_": "comfyui_agent",
    "comfyui_generator": "comfyui_agent",
    "image_generator": "comfyui_agent",
    "imagegenerator": "comfyui_agent",
    # Unity
    "unityagent": "unity_developer",
    "unity_agent": "unity_developer",
    "developer": "unity_developer",
    "unity_dev": "unity_developer",
    "unitydeveloper": "unity_developer",
    # QA
    "qa": "qa_engineer",
    "qa_tester": "qa_engineer",
    "qatester": "qa_engineer",
    "qaengineer": "qa_engineer",
    # PM
    "pm": "project_manager",
    "projectmanager": "project_manager",
    # TA
    "tech_artist": "technical_artist",
    "ta": "technical_artist",
    "technicalartist": "technical_artist",
}

# 关键词映射 — 当精确匹配失败时提取关键词
# 格式: {关键词: 标准值}
KEYWORD_MAP: dict[str, str] = {
    "blender": "modeler_3d",
    "comfyui": "comfyui_agent",
    "unity": "unity_developer",
    "modeler": "modeler_3d",
    "concept": "concept_artist",
    "artist": "concept_artist",
    "developer": "unity_developer",
    "qa": "qa_engineer",
    "manager": "project_manager",
    "designer": "system_designer",
    "narrative": "narrative_designer",
    "level": "level_designer",
    "animator": "animator",
    "vfx": "vfx_artist",
    "ui": "ui_ux_designer",
    "ux": "ui_ux_designer",
    "audio": "audio_designer",
    "sound": "audio_designer",
    "art_director": "art_director",
    "artdirector": "art_director",
    "technical": "technical_artist",
    "project": "project_manager",
}

# 默认兜底值
DEFAULT_FALLBACK = "project_manager"


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#  匹配函数
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

def normalize_agent_name(raw: str, threshold: float = 0.65) -> str:
    """
    将不规范的 agent 名称映射到标准名称。

    匹配优先级（7 层）:
      1. 空值 → 默认值
      2. 别名表精确匹配
      3. 标准集合精确匹配
      4. CamelCase 拆分后再查别名表/标准集合
      5. 去 _agent 后缀后再查别名表
      6. 关键词提取匹配
      7. 编辑距离模糊匹配（difflib）

    Args:
        raw: 原始 agent 名称（可能不规范）
        threshold: 模糊匹配最低相似度阈值 (0.0~1.0)

    Returns:
        标准 agent 名称，无法匹配时返回原始值或默认值
    """
    if not raw:
        return DEFAULT_FALLBACK

    raw_stripped = raw.strip()
    normalized = raw_stripped.lower().replace(" ", "_")

    # 1. 别名表精确匹配
    if normalized in ALIAS_MAP:
        return ALIAS_MAP[normalized]

    # 2. 标准集合精确匹配
    if normalized in STANDARD_AGENTS:
        return normalized

    # 3. CamelCase 拆分
    camel = re.sub(r'([A-Z])', r'_\1', raw_stripped).lower().strip('_')
    if camel in ALIAS_MAP:
        return ALIAS_MAP[camel]
    if camel in STANDARD_AGENTS:
        return camel

    # 4. 去 _agent / agent 后缀
    no_suffix = normalized.replace("_agent", "").replace("agent", "")
    if no_suffix in ALIAS_MAP:
        return ALIAS_MAP[no_suffix]
    # 反向查找别名表
    for alias, target in ALIAS_MAP.items():
        alias_clean = alias.replace("_agent", "").replace("agent", "")
        if alias_clean == no_suffix:
            return target

    # 5. 关键词提取
    for keyword, target in KEYWORD_MAP.items():
        if keyword in normalized or keyword in camel:
            return target

    # 6. 编辑距离模糊匹配（兜底）
    best_match = _fuzzy_match(normalized, list(STANDARD_AGENTS) + list(ALIAS_MAP.values()), threshold)
    if best_match:
        return best_match

    # 7. 无法匹配，返回默认
    return DEFAULT_FALLBACK


def _fuzzy_match(target: str, candidates: list[str], threshold: float) -> Optional[str]:
    """
    使用 difflib.SequenceMatcher 计算编辑距离相似度。

    Args:
        target: 目标字符串
        candidates: 候选列表
        threshold: 最低相似度阈值

    Returns:
        最匹配的候选项，或 None（低于阈值）
    """
    best_score = 0.0
    best_candidate = None

    for candidate in candidates:
        score = SequenceMatcher(None, target, candidate).ratio()
        if score > best_score:
            best_score = score
            best_candidate = candidate

    if best_score >= threshold:
        return best_candidate
    return None


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#  通用 FuzzyMatcher 类（可复用于其他领域）
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

@dataclass
class FuzzyMatcher:
    """
    通用模糊匹配器，可复用于 agent 名称、任务名称、文件路径等任何需要标准化的场景。

    使用方式:
        matcher = FuzzyMatcher(
            standards={"read", "write", "delete"},
            aliases={"r": "read", "w": "write", "del": "delete"},
            keywords={},
            threshold=0.6,
            default="read",
        )
        matcher.normalize("reed")  # → "read" (模糊匹配)
    """

    standards: frozenset
    aliases: dict = field(default_factory=dict)
    keywords: dict = field(default_factory=dict)
    threshold: float = 0.65
    default: str = ""

    def normalize(self, raw: str) -> str:
        """将原始值映射到标准值"""
        if not raw:
            return self.default

        normalized = raw.strip().lower().replace(" ", "_")

        # 别名表
        if normalized in self.aliases:
            return self.aliases[normalized]

        # 标准集合
        if normalized in self.standards:
            return normalized

        # CamelCase 拆分
        camel = re.sub(r'([A-Z])', r'_\1', raw.strip()).lower().strip('_')
        if camel in self.aliases:
            return self.aliases[camel]
        if camel in self.standards:
            return camel

        # 去 _agent / agent 后缀
        no_suffix = normalized.replace("_agent", "").replace("agent", "")
        for alias, target in self.aliases.items():
            alias_clean = alias.replace("_agent", "").replace("agent", "")
            if alias_clean == no_suffix:
                return target

        # 关键词
        for keyword, target in self.keywords.items():
            if keyword in normalized or keyword in camel:
                return target

        # 模糊匹配
        all_candidates = list(self.standards) + list(set(self.aliases.values()))
        best = _fuzzy_match(normalized, all_candidates, self.threshold)
        if best:
            return best

        return self.default


# 全局快捷引用
_agent_matcher = FuzzyMatcher(
    standards=STANDARD_AGENTS,
    aliases=ALIAS_MAP,
    keywords=KEYWORD_MAP,
    threshold=0.65,
    default=DEFAULT_FALLBACK,
)


def fast_normalize(raw: str) -> str:
    """快捷调用：一行完成 agent 名称标准化"""
    return _agent_matcher.normalize(raw)
