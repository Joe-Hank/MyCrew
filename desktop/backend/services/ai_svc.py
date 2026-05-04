"""
AI 对话服务 (右侧 AI 侧栏直连 LLM)

管理多模型会话, 流式输出逐 token 通过 EventBus 发布
支持 Claude/GPT/Qwen/GLM/Deepseek, Thinking 模式开关
会话持久化到 SQLite
"""
from __future__ import annotations

import asyncio
import logging
import os
import uuid
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from db import Database
    from event_bus import EventBus

logger = logging.getLogger(__name__)

# 模型提供商映射 (key = 前端 AI_PROVIDERS.id)
PROVIDER_MAP = {
    "claude": "anthropic",
    "gpt": "openai",
    "gpt4": "openai",
    "gpt4o": "openai",
    "deepseek": "deepseek",
    "qwen": "dashscope",
    "qwen-max": "dashscope",
    "qwen-turbo": "dashscope",
    "glm": "zhipu",
}

# 前端 model id → 实际 API model_name 映射
# 未列出的 model id 使用 provider_configs 中的默认值
MODEL_NAME_OVERRIDE = {
    "qwen": "qwen-plus",
    "qwen-max": "qwen-max",
    "qwen-turbo": "qwen-turbo",
}


class AIService:
    def __init__(self, event_bus: EventBus, db: Database):
        self._bus = event_bus
        self._db = db
        self._tables_ready = False

    async def ensure_tables(self) -> None:
        """确保 AI 相关表存在 (需在 lifespan 中调用)"""
        if self._tables_ready:
            return
        await self._db.conn.execute("""
            CREATE TABLE IF NOT EXISTS ai_sessions (
                id TEXT PRIMARY KEY,
                model TEXT NOT NULL,
                title TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """)
        await self._db.conn.execute("""
            CREATE TABLE IF NOT EXISTS ai_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (session_id) REFERENCES ai_sessions(id)
            )
        """)
        await self._db.conn.commit()
        self._tables_ready = True

    # ------------------------------------------------------------------
    # 公开接口
    # ------------------------------------------------------------------

    async def _emit_log(self, level: str, message: str) -> None:
        """发送日志到前端 LogBar"""
        now = datetime.now().isoformat(timespec="milliseconds")
        await self._bus.publish("log.entry", {
            "timestamp": now,
            "level": level,
            "module": "AI",
            "message": message,
        })

    async def send(
        self,
        model: str,
        session_id: str,
        message: str,
        reference_files: list[str] | None = None,
        thinking: bool = False,
        sub_model: str | None = None,
    ) -> str:
        """发送消息给 LLM, 流式输出通过 EventBus 推送"""
        await self._emit_log("INFO", f"收到消息 model={model} session={session_id[:8]}... len={len(message)}")
        await self.ensure_tables()

        if not session_id:
            session_id = str(uuid.uuid4())

        # 确保 session 存在
        await self._ensure_session(session_id, model)

        # 保存用户消息
        await self._save_message(session_id, "user", message)

        # 构建 messages
        history = await self._load_history(session_id, limit=20)
        messages = self._build_messages(history, reference_files)
        await self._emit_log("DEBUG", f"构建消息完成: {len(messages)} 条, 参考文件: {len(reference_files or [])}")

        # 调用 LLM
        provider = PROVIDER_MAP.get(model, model)
        await self._emit_log("INFO", f"调用 LLM: model={model} provider={provider}")
        full_response = ""

        try:
            if provider == "anthropic":
                full_response = await self._call_anthropic(
                    messages, model, session_id, thinking
                )
            elif provider == "openai":
                full_response = await self._call_openai(
                    messages, model, session_id
                )
            else:
                # 通用 OpenAI 兼容接口
                full_response = await self._call_openai_compatible(
                    messages, model, session_id, provider, sub_model
                )
            await self._emit_log("INFO", f"LLM 响应完成: {len(full_response)} 字符")
        except ImportError as e:
            full_response = f"[错误] 缺少 SDK: {e}. 请安装对应的 Python 包。"
            await self._emit_log("ERROR", f"缺少 SDK: {e}")
            await self._bus.publish("ai.token", {
                "session_id": session_id,
                "token": full_response,
                "done": True,
            })
            await self._bus.publish("ai.message_done", {
                "session_id": session_id,
                "model": model,
            })
        except Exception as e:
            full_response = f"[错误] LLM 调用失败: {e}"
            logger.exception("LLM call failed for model=%s", model)
            await self._emit_log("ERROR", f"LLM 调用失败: model={model} error={e}")
            await self._bus.publish("ai.token", {
                "session_id": session_id,
                "token": full_response,
                "done": True,
            })
            await self._bus.publish("ai.message_done", {
                "session_id": session_id,
                "model": model,
            })

        # 保存助手回复
        await self._save_message(session_id, "assistant", full_response)

        return full_response

    async def get_sessions(self, model: str | None = None) -> list[dict[str, Any]]:
        """获取会话列表"""
        await self.ensure_tables()
        if model:
            cursor = await self._db.conn.execute(
                "SELECT id, model, title, created_at, updated_at FROM ai_sessions WHERE model = ? ORDER BY updated_at DESC",
                (model,),
            )
        else:
            cursor = await self._db.conn.execute(
                "SELECT id, model, title, created_at, updated_at FROM ai_sessions ORDER BY updated_at DESC"
            )
        rows = await cursor.fetchall()
        return [
            {"id": r[0], "model": r[1], "title": r[2], "created_at": r[3], "updated_at": r[4]}
            for r in rows
        ]

    async def get_history(self, session_id: str) -> list[dict[str, Any]]:
        """获取会话历史"""
        await self.ensure_tables()
        cursor = await self._db.conn.execute(
            "SELECT id, session_id, role, content, created_at FROM ai_messages WHERE session_id = ? ORDER BY created_at ASC",
            (session_id,),
        )
        rows = await cursor.fetchall()
        return [
            {"id": r[0], "session_id": r[1], "role": r[2], "content": r[3], "created_at": r[4]}
            for r in rows
        ]

    # ------------------------------------------------------------------
    # LLM 调用 (各提供商)
    # ------------------------------------------------------------------

    async def _call_anthropic(
        self, messages: list[dict], model: str, session_id: str, thinking: bool
    ) -> str:
        """调用 Anthropic Claude API"""
        import anthropic

        client = anthropic.AsyncAnthropic()
        full = ""

        kwargs: dict[str, Any] = {
            "model": "claude-sonnet-4-20250514",
            "max_tokens": 4096,
            "messages": messages,
        }

        if thinking:
            kwargs["metadata"] = {"thinking": True}

        async with client.messages.stream(**kwargs) as stream:
            async for text in stream.text_stream:
                full += text
                await self._bus.publish("ai.token", {
                    "session_id": session_id,
                    "token": text,
                    "done": False,
                })

        await self._bus.publish("ai.token", {
            "session_id": session_id,
            "token": "",
            "done": True,
        })
        await self._bus.publish("ai.message_done", {
            "session_id": session_id,
            "model": model,
        })
        return full

    async def _call_openai(
        self, messages: list[dict], model: str, session_id: str
    ) -> str:
        """调用 OpenAI API"""
        import openai

        client = openai.AsyncOpenAI()
        full = ""

        stream = await client.chat.completions.create(
            model="gpt-4o",
            messages=messages,
            max_tokens=4096,
            stream=True,
        )

        async for chunk in stream:
            delta = chunk.choices[0].delta if chunk.choices else None
            if delta and delta.content:
                full += delta.content
                await self._bus.publish("ai.token", {
                    "session_id": session_id,
                    "token": delta.content,
                    "done": False,
                })

        await self._bus.publish("ai.token", {
            "session_id": session_id,
            "token": "",
            "done": True,
        })
        await self._bus.publish("ai.message_done", {
            "session_id": session_id,
            "model": model,
        })
        return full

    async def _call_openai_compatible(
        self, messages: list[dict], model: str, session_id: str, provider: str,
        sub_model: str | None = None,
    ) -> str:
        """调用 OpenAI 兼容接口 (Deepseek/Qwen/GLM 等)"""
        import openai

        # 各提供商的配置 (api_key_env: 对应的环境变量名)
        provider_configs = {
            "deepseek": {
                "base_url": "https://api.deepseek.com/v1",
                "api_key_env": "DEEPSEEK_API_KEY",
                "model_name": "deepseek-v4-flash",
                "max_tokens": 4096,
            },
            "dashscope": {
                "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
                "api_key_env": "OPENAI_API_KEY",  # Qwen 复用 OPENAI_API_KEY
                "model_name": "qwen-plus",
                "max_tokens": 8192,
            },
            "zhipu": {
                "base_url": "https://open.bigmodel.cn/api/paas/v4",
                "api_key_env": "ZHIPUAI_API_KEY",
                "model_name": "glm-4",
                "max_tokens": 4096,
            },
        }

        config = provider_configs.get(provider)
        if not config:
            return f"[错误] 未知提供商: {provider}"

        api_key = os.environ.get(config["api_key_env"], "")
        if not api_key:
            err = f"[错误] 未配置 API Key: 请在 .env 中设置 {config['api_key_env']}"
            await self._emit_log("ERROR", err)
            await self._bus.publish("ai.token", {
                "session_id": session_id,
                "token": err,
                "done": True,
            })
            await self._bus.publish("ai.message_done", {
                "session_id": session_id,
                "model": model,
            })
            return err

        # 优先使用前端传来的 sub_model, 其次查 MODEL_NAME_OVERRIDE, 最后用 provider 默认值
        actual_model = sub_model or MODEL_NAME_OVERRIDE.get(model, config["model_name"])

        client = openai.AsyncOpenAI(base_url=config["base_url"], api_key=api_key)
        full = ""

        stream = await client.chat.completions.create(
            model=actual_model,
            messages=messages,
            max_tokens=config["max_tokens"],
            stream=True,
        )

        async for chunk in stream:
            delta = chunk.choices[0].delta if chunk.choices else None
            if delta and delta.content:
                full += delta.content
                await self._bus.publish("ai.token", {
                    "session_id": session_id,
                    "token": delta.content,
                    "done": False,
                })

        await self._bus.publish("ai.token", {
            "session_id": session_id,
            "token": "",
            "done": True,
        })
        await self._bus.publish("ai.message_done", {
            "session_id": session_id,
            "model": model,
        })
        return full

    # ------------------------------------------------------------------
    # 内部辅助
    # ------------------------------------------------------------------

    def _build_messages(
        self, history: list[dict], reference_files: list[str] | None
    ) -> list[dict[str, str]]:
        """构建 LLM messages 数组"""
        messages: list[dict[str, str]] = []

        # System prompt
        system_parts = ["你是 MyCrew Desktop 的 AI 助手，帮助用户管理 CrewAI 工作流。"]
        if reference_files:
            system_parts.append("\n参考文件内容:")
            for fp in reference_files[:5]:  # 最多 5 个文件
                try:
                    from pathlib import Path
                    content = Path(fp).read_text(encoding="utf-8", errors="replace")[:8000]
                    system_parts.append(f"\n--- {fp} ---\n{content}")
                except Exception:
                    system_parts.append(f"\n--- {fp} --- [读取失败]")

        messages.append({"role": "system", "content": "\n".join(system_parts)})

        # 历史消息
        for msg in history:
            messages.append({
                "role": msg["role"],
                "content": msg["content"],
            })

        return messages

    async def _ensure_session(self, session_id: str, model: str) -> None:
        """确保 session 存在"""
        now = datetime.now(timezone.utc).isoformat()
        cursor = await self._db.conn.execute(
            "SELECT id FROM ai_sessions WHERE id = ?", (session_id,)
        )
        existing = await cursor.fetchone()
        if not existing:
            await self._db.conn.execute(
                "INSERT INTO ai_sessions (id, model, title, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
                (session_id, model, "", now, now),
            )
        else:
            await self._db.conn.execute(
                "UPDATE ai_sessions SET updated_at = ? WHERE id = ?",
                (now, session_id),
            )
        await self._db.conn.commit()

    async def _save_message(self, session_id: str, role: str, content: str) -> None:
        """保存消息到 SQLite"""
        now = datetime.now(timezone.utc).isoformat()
        await self._db.conn.execute(
            "INSERT INTO ai_messages (session_id, role, content, created_at) VALUES (?, ?, ?, ?)",
            (session_id, role, content, now),
        )
        await self._db.conn.commit()

    async def _load_history(self, session_id: str, limit: int = 20) -> list[dict]:
        """加载最近 N 条历史消息"""
        cursor = await self._db.conn.execute(
            "SELECT role, content FROM ai_messages WHERE session_id = ? ORDER BY created_at DESC LIMIT ?",
            (session_id, limit),
        )
        rows = await cursor.fetchall()
        result = [{"role": r[0], "content": r[1]} for r in rows]
        result.reverse()  # 按时间正序
        return result
