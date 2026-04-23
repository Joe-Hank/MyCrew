"""
权限控制模块
===========

为 CrewAI Agent 提供项目级文件系统权限控制：
  - 路径白名单：仅允许操作指定目录
  - 操作分级：普通操作自动放行，高危操作需用户确认
  - 审计日志：所有文件操作留痕
"""

import logging
import os
import re
import time
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Optional

logger = logging.getLogger("crewai_permissions")


class RiskLevel(Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class OpType(Enum):
    READ = "read"
    CREATE = "create"
    MODIFY = "modify"
    DELETE = "delete"
    EXECUTE = "execute"


# 高危文件模式 — 匹配到这些模式的文件操作强制要求用户确认
HIGH_RISK_PATTERNS = [
    r"\.unity$",          # Unity 场景文件
    r"\.prefab$",         # Prefab 文件
    r"\.asset$",          # Asset 文件
    r"ProjectSettings/",  # 项目设置目录
    r"Packages/manifest\.json$",
    r"\.meta$",           # Unity meta 文件（删除时高危）
    r"\.cs$",             # C# 脚本（删除时高危）
]

# 禁止操作的路径模式
BLOCKED_PATTERNS = [
    r"Library/",          # Unity 缓存，不应手动修改
    r"Temp/",
    r"obj/",
    r"\.git/",
]


@dataclass
class AuditEntry:
    timestamp: float
    op_type: OpType
    path: str
    risk: RiskLevel
    approved: bool
    agent: str = ""
    detail: str = ""


@dataclass
class PermissionPolicy:
    """项目级权限策略。"""
    allowed_roots: list[str] = field(default_factory=list)
    allowed_ops: list[OpType] = field(default_factory=lambda: list(OpType))
    high_risk_patterns: list[str] = field(default_factory=lambda: list(HIGH_RISK_PATTERNS))
    blocked_patterns: list[str] = field(default_factory=lambda: list(BLOCKED_PATTERNS))
    require_confirm_on_delete: bool = True
    require_confirm_on_high_risk: bool = True
    max_files_per_batch: int = 20


class PermissionManager:
    """
    权限管理器 — 单例，在 main.py 启动时初始化。

    职责：
      1. 校验文件路径是否在白名单内
      2. 判定操作风险等级
      3. 高危操作时请求用户确认
      4. 记录审计日志
    """

    _instance: Optional["PermissionManager"] = None

    def __init__(self, policy: PermissionPolicy):
        self.policy = policy
        self.audit_log: list[AuditEntry] = []
        self._setup_logging()

    @classmethod
    def init(cls, policy: PermissionPolicy) -> "PermissionManager":
        cls._instance = cls(policy)
        logger.info("PermissionManager initialized. Allowed roots: %s", policy.allowed_roots)
        return cls._instance

    @classmethod
    def get(cls) -> "PermissionManager":
        if cls._instance is None:
            raise RuntimeError("PermissionManager not initialized. Call PermissionManager.init() first.")
        return cls._instance

    def _setup_logging(self):
        log_dir = Path("output/logs")
        log_dir.mkdir(parents=True, exist_ok=True)
        fh = logging.FileHandler(log_dir / "permission_audit.log", encoding="utf-8")
        fh.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
        logger.addHandler(fh)
        logger.setLevel(logging.INFO)

    # ── 路径校验 ──────────────────────────────────────────

    def _normalize(self, path: str) -> Path:
        return Path(os.path.normpath(path)).resolve()

    def is_path_allowed(self, path: str) -> bool:
        norm = self._normalize(path)
        for root in self.policy.allowed_roots:
            root_p = self._normalize(root)
            try:
                norm.relative_to(root_p)
                return True
            except ValueError:
                continue
        return False

    def is_path_blocked(self, path: str) -> bool:
        norm_str = str(self._normalize(path)).replace("\\", "/")
        return any(re.search(p, norm_str) for p in self.policy.blocked_patterns)

    # ── 风险评估 ──────────────────────────────────────────

    def assess_risk(self, op: OpType, path: str) -> RiskLevel:
        if op == OpType.DELETE:
            return RiskLevel.HIGH
        norm_str = str(self._normalize(path)).replace("\\", "/")
        if any(re.search(p, norm_str) for p in self.policy.high_risk_patterns):
            if op in (OpType.MODIFY, OpType.CREATE):
                return RiskLevel.HIGH
            return RiskLevel.MEDIUM
        if op == OpType.READ:
            return RiskLevel.LOW
        return RiskLevel.MEDIUM

    # ── 授权检查（核心入口） ──────────────────────────────

    def check(self, op: OpType, path: str, agent: str = "") -> bool:
        if not self.is_path_allowed(path):
            self._log(op, path, RiskLevel.HIGH, False, agent, "path not in whitelist")
            return False

        if self.is_path_blocked(path):
            self._log(op, path, RiskLevel.HIGH, False, agent, "path is blocked")
            return False

        if op not in self.policy.allowed_ops:
            self._log(op, path, RiskLevel.HIGH, False, agent, "operation not allowed")
            return False

        risk = self.assess_risk(op, path)

        if risk == RiskLevel.HIGH and self.policy.require_confirm_on_high_risk:
            approved = self._request_user_confirm(op, path, agent)
            self._log(op, path, risk, approved, agent, "user confirmation requested")
            return approved

        self._log(op, path, risk, True, agent, "auto-approved")
        return True

    # ── 用户确认 ──────────────────────────────────────────

    def _request_user_confirm(self, op: OpType, path: str, agent: str) -> bool:
        print(f"\n{'='*60}")
        print(f"  ⚠ HIGH-RISK OPERATION — User Confirmation Required")
        print(f"{'='*60}")
        print(f"  Agent  : {agent or 'unknown'}")
        print(f"  Action : {op.value}")
        print(f"  Target : {path}")
        print(f"  Risk   : HIGH")
        print(f"{'='*60}")
        try:
            answer = input("  Approve? [y/N]: ").strip().lower()
            return answer in ("y", "yes")
        except (EOFError, KeyboardInterrupt):
            return False

    # ── 日志 ──────────────────────────────────────────────

    def _log(self, op: OpType, path: str, risk: RiskLevel, approved: bool, agent: str, detail: str):
        entry = AuditEntry(
            timestamp=time.time(),
            op_type=op,
            path=path,
            risk=risk,
            approved=approved,
            agent=agent,
            detail=detail,
        )
        self.audit_log.append(entry)
        status = "APPROVED" if approved else "DENIED"
        logger.info("[%s] %s %s | agent=%s | %s | %s", status, op.value, path, agent, risk.value, detail)

    def get_audit_summary(self) -> dict:
        total = len(self.audit_log)
        denied = sum(1 for e in self.audit_log if not e.approved)
        high_risk = sum(1 for e in self.audit_log if e.risk == RiskLevel.HIGH)
        return {
            "total_operations": total,
            "denied": denied,
            "high_risk": high_risk,
            "approved": total - denied,
        }
