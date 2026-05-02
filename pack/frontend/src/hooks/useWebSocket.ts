import { useEffect, useRef } from "react";
import type { WSMessage, EventType } from "@/types/events";
import { useProjectStore } from "@/stores/useProjectStore";
import { useTaskStore } from "@/stores/useTaskStore";
import { useMCPStore } from "@/stores/useMCPStore";
import { useAIStore } from "@/stores/useAIStore";
import { useAgentStore } from "@/stores/useAgentStore";
import { useLogStore } from "@/stores/useLogStore";
import { useHardwareStore } from "@/stores/useHardwareStore";

const API_HOST = `${window.location.hostname}:18321`;
const WS_URL = `ws://${API_HOST}/ws`;
const API_BASE = `http://${API_HOST}/api`;
const RECONNECT_DELAY_MS = 2000;

/**
 * 全局 WebSocket 连接 + 事件分发到各 Store
 *
 * 使用方式: 在 AppShell 顶层调用一次 useWebSocket()
 */
export function useWebSocket() {
  const wsRef = useRef<WebSocket | null>(null);
  const reconnectTimer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);

  useEffect(() => {
    let disposed = false;

    function connect() {
      if (disposed) return;

      const ws = new WebSocket(WS_URL);
      wsRef.current = ws;

      ws.onopen = () => {
        if (disposed) { ws.close(); return; }
        console.log("[WS] Connected");
        // 连接成功后请求全量状态同步
        fetch(`${API_BASE}/state/snapshot`)
          .then((r) => r.json())
          .then((snapshot) => {
            if (snapshot.ok) {
              applySnapshot(snapshot.data);
            }
          })
          .catch(console.error);
      };

      ws.onmessage = (event) => {
        const msg: WSMessage = JSON.parse(event.data);
        dispatch(msg);
      };

      ws.onclose = () => {
        if (disposed) return;
        console.log("[WS] Disconnected, reconnecting...");
        reconnectTimer.current = setTimeout(connect, RECONNECT_DELAY_MS);
      };

      ws.onerror = (err) => {
        console.error("[WS] Error:", err);
        ws.close();
      };
    }

    connect();

    return () => {
      disposed = true;
      clearTimeout(reconnectTimer.current);
      wsRef.current?.close();
    };
  }, []);
}

/** 全量快照写入各 store */
function applySnapshot(data: Record<string, unknown>) {
  if (data.projects) {
    useProjectStore.getState().setProjects(data.projects as any);
  }
  if (data.tasks) {
    useTaskStore.getState().setTasks(data.tasks as any);
  }
  if (data.mcpConnections) {
    useMCPStore.getState().setConnections(data.mcpConnections as any);
  }
  if (data.hardware) {
    useHardwareStore.getState().update(data.hardware as any);
  }
}

/** 增量事件分发 */
function dispatch(msg: WSMessage) {
  const domain = msg.type.split(".")[0] as string;

  switch (domain) {
    case "project":
      handleProjectEvent(msg.type, msg.data);
      break;
    case "task":
      handleTaskEvent(msg.type, msg.data);
      break;
    case "mcp":
      handleMCPEvent(msg.type, msg.data);
      break;
    case "ai":
      handleAIEvent(msg.type, msg.data);
      break;
    case "agent":
      handleAgentEvent(msg.type, msg.data);
      break;
    case "log":
      useLogStore.getState().addEntry(msg.data as any);
      break;
    case "hardware":
      useHardwareStore.getState().update(msg.data as any);
      break;
  }
}

function handleProjectEvent(type: EventType, data: unknown) {
  const store = useProjectStore.getState();
  const d = data as any;
  switch (type) {
    case "project.state_changed":
      store.updateProject(d.id, { state: d.state });
      break;
    case "project.progress":
      store.updateProject(d.id, {
        task_completed: d.completed,
        task_total: d.total,
      });
      break;
  }
}

function handleTaskEvent(type: EventType, data: unknown) {
  const store = useTaskStore.getState();
  const d = data as any;
  switch (type) {
    case "task.progress":
      store.updateTask(d.task_id, { status: d.status });
      if (d.completed !== undefined) {
        store.setProgress(d.completed, d.total);
      }
      break;
    case "task.output":
      store.appendOutput(d.task_id, d.text);
      break;
    case "task.stalled":
      store.updateTask(d.task_id, { status: "stalled" });
      break;
    case "task.completed":
      store.updateTask(d.task_id, { status: "completed", duration_s: d.duration_s ?? 0 });
      break;
    case "task.failed":
      store.updateTask(d.task_id, { status: "failed" });
      break;
  }
}

function handleMCPEvent(type: EventType, data: unknown) {
  const store = useMCPStore.getState();
  const d = data as any;
  switch (type) {
    case "mcp.connected":
      store.updateConnection(d.name, { status: "connected" });
      break;
    case "mcp.disconnected":
      store.updateConnection(d.name, { status: "disconnected" });
      break;
    case "mcp.tool_call":
      // tool call events logged only, no store action needed
      break;
  }
}

function handleAIEvent(type: EventType, data: unknown) {
  const store = useAIStore.getState();
  const d = data as any;
  switch (type) {
    case "ai.token":
      store.appendStreamToken(d.token);
      break;
    case "ai.message_done":
      store.addMessage(d.model ?? store.activeModel, {
        role: "assistant",
        content: store.streamingToken,
      });
      store.clearStream();
      break;
    case "ai.compression":
      store.updateCompression(d.token_used, d.threshold);
      break;
  }
}

function handleAgentEvent(type: EventType, data: unknown) {
  const store = useAgentStore.getState();
  const d = data as any;
  switch (type) {
    case "agent.skill_added":
      store.addSkill(d.agent_id, d.skill);
      break;
    case "agent.status_changed":
      // agent status updates not yet in store
      break;
  }
}
