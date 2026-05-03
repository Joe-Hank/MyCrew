"""
Agent/Crew YAML CRUD 服务

读取 crewai_workflow/config/agents/*.yaml 中的 Agent 配置
读取 crewai_workflow/crews/ 中的 Crew 注册信息
更新 Agent YAML, 管理技能积累记录
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import TYPE_CHECKING, Any

import yaml

if TYPE_CHECKING:
    from db import Database

logger = logging.getLogger(__name__)

# 默认 Agent 配置目录 (相对于项目根)
DEFAULT_AGENTS_DIR = Path("src/crewai_workflow/config/agents")
DEFAULT_CREWS_DIR = Path("src/crewai_workflow/crews")


class AgentService:
    def __init__(self, db: Database, project_root: str | Path | None = None):
        self._db = db
        self._root = Path(project_root) if project_root else Path.cwd()
        self._agents_dir = self._root / DEFAULT_AGENTS_DIR
        self._crews_dir = self._root / DEFAULT_CREWS_DIR

    # ------------------------------------------------------------------
    # Agent CRUD
    # ------------------------------------------------------------------

    async def list_agents(self) -> list[dict[str, Any]]:
        """列出所有 Agent 配置"""
        raw_agents: list[dict[str, Any]] = []

        if not self._agents_dir.exists():
            logger.warning("Agents dir not found: %s", self._agents_dir)
            return raw_agents

        for yaml_file in sorted(self._agents_dir.glob("*.yaml")):
            try:
                data = self._read_yaml(yaml_file)
                if isinstance(data, dict):
                    # 单 agent 文件
                    data["_key"] = yaml_file.stem
                    data["_file"] = str(yaml_file)
                    raw_agents.append(data)
                elif isinstance(data, list):
                    # 多 agent 文件
                    for item in data:
                        if isinstance(item, dict):
                            item.setdefault("_key", yaml_file.stem)
                            item["_file"] = str(yaml_file)
                            raw_agents.append(item)
            except Exception:
                logger.exception("Failed to read agent file: %s", yaml_file)

        # 也扫描 .yml 文件
        for yaml_file in sorted(self._agents_dir.glob("*.yml")):
            try:
                data = self._read_yaml(yaml_file)
                if isinstance(data, dict):
                    data["_key"] = yaml_file.stem
                    data["_file"] = str(yaml_file)
                    raw_agents.append(data)
            except Exception:
                logger.exception("Failed to read agent file: %s", yaml_file)

        return [self._normalize_agent(a) for a in raw_agents]

    async def get_agent(self, key: str) -> dict[str, Any]:
        """获取单个 Agent 配置"""
        agents = await self.list_agents()
        for agent in agents:
            if agent.get("key") == key:
                return agent
        raise FileNotFoundError(f"Agent not found: {key}")

    async def update_agent(self, key: str, data: dict[str, Any]) -> dict[str, Any]:
        """更新 Agent 配置"""
        agent = await self.get_agent(key)
        file_path = Path(agent["_file"])

        if not file_path.exists():
            raise FileNotFoundError(f"Agent file not found: {file_path}")

        # 移除内部字段
        update_data = {k: v for k, v in data.items() if not k.startswith("_")}

        # 读取原文件, 合并更新
        current = self._read_yaml(file_path)
        if isinstance(current, dict):
            current.update(update_data)
            self._write_yaml(file_path, current)
        else:
            raise ValueError("Cannot update multi-agent file with single agent data")

        logger.info("Agent [%s] updated", key)
        return await self.get_agent(key)

    # ------------------------------------------------------------------
    # Crew 列表
    # ------------------------------------------------------------------

    async def list_crews(self) -> list[dict[str, Any]]:
        """列出所有 Crew 配置"""
        crews: list[dict[str, Any]] = []

        if not self._crews_dir.exists():
            logger.warning("Crews dir not found: %s", self._crews_dir)
            return crews

        # 扫描 crews 目录下的 Python 文件, 提取 crew 信息
        for py_file in sorted(self._crews_dir.glob("*.py")):
            if py_file.name.startswith("_"):
                continue
            try:
                content = py_file.read_text(encoding="utf-8", errors="replace")
                agent_refs: list[str] = []
                task_count = 0
                process_type = "sequential"
                # 简单解析: 查找 agent 引用、task 数量、process 类型
                for line in content.splitlines():
                    stripped = line.strip()
                    if "Agent(" in stripped or "agent" in stripped.lower():
                        if "=" in stripped:
                            var_name = stripped.split("=")[0].strip()
                            if var_name and not var_name.startswith("#"):
                                agent_refs.append(var_name)
                    if "Task(" in stripped:
                        task_count += 1
                    if "hierarchical" in stripped.lower():
                        process_type = "hierarchical"
                crew_info: dict[str, Any] = {
                    "key": py_file.stem,
                    "name": py_file.stem,
                    "file": str(py_file),
                    "agents": agent_refs,
                    "process_type": process_type,
                    "task_count": task_count,
                }
                crews.append(crew_info)
            except Exception:
                logger.exception("Failed to parse crew file: %s", py_file)

        return crews

    # ------------------------------------------------------------------
    # 技能积累
    # ------------------------------------------------------------------

    async def get_skills(self, agent_key: str) -> list[dict[str, Any]]:
        """获取 Agent 技能积累记录"""
        try:
            cursor = await self._db.conn.execute(
                "SELECT * FROM skill_pool WHERE agent_name = ? ORDER BY created_at DESC",
                (agent_key,),
            )
            rows = await cursor.fetchall()
            return [
                {
                    "id": r[0],
                    "agent_name": r[1],
                    "task_id": r[2],
                    "tags": r[3],
                    "summary": r[4],
                    "token_before": r[5],
                    "token_after": r[6],
                    "created_at": r[7],
                }
                for r in rows
            ]
        except Exception:
            logger.debug("skill_pool table may not exist yet")
            return []

    # ------------------------------------------------------------------
    # 内部
    # ------------------------------------------------------------------

    @staticmethod
    def _normalize_agent(raw: dict[str, Any]) -> dict[str, Any]:
        """将 YAML 原始数据规范化为前端 AgentConfig 格式"""
        key = raw.get("_key", "unknown")
        return {
            "key": key,
            "name": raw.get("name", key),
            "role": raw.get("role", ""),
            "goal": raw.get("goal", ""),
            "backstory": raw.get("backstory", ""),
            "model": raw.get("model", raw.get("llm", "")),
            "tools_preset": raw.get("tools_preset", ""),
            "mcps": raw.get("mcps", raw.get("tools", [])) or [],
            "constraints": raw.get("constraints", []) or [],
            "available": True,
            "unavailable_reason": None,
            # 保留内部字段供 update 使用
            "_key": key,
            "_file": raw.get("_file", ""),
        }

    @staticmethod
    def _read_yaml(path: Path) -> Any:
        with open(path, "r", encoding="utf-8") as f:
            return yaml.safe_load(f) or {}

    @staticmethod
    def _write_yaml(path: Path, data: Any) -> None:
        with open(path, "w", encoding="utf-8") as f:
            yaml.dump(data, f, default_flow_style=False, allow_unicode=True, sort_keys=False)
