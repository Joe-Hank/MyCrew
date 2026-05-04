/**
 * WebSocket 事件类型定义
 * 所有 WS 消息格式: { type: EventType, data: EventData }
 */

export type EventType =
  | "project.state_changed"
  | "project.state"
  | "project.progress"
  | "project.prd_ready"
  | "task.progress"
  | "task.output"
  | "task.stalled"
  | "task.completed"
  | "task.failed"
  | "task.user_input_required"
  | "mcp.status"
  | "mcp.status_changed"
  | "mcp.connected"
  | "mcp.disconnected"
  | "mcp.tool_call"
  | "log.entry"
  | "ai.token"
  | "ai.message_done"
  | "ai.compression"
  | "agent.skill"
  | "agent.skill_added"
  | "agent.status_changed"
  | "hardware.stats";

export interface WSMessage<T = unknown> {
  type: EventType;
  data: T;
}

// --- 各事件 data 类型 ---

export interface ProjectStateChanged {
  project_id: string;
  old_state: string;
  new_state: string;
}

export interface TaskProgress {
  project_id: string;
  task_id: string;
  status: "pending" | "executing" | "completed" | "failed" | "skipped" | "paused";
  completed: number;
  total: number;
  output_preview?: string;
  agent?: string;
  duration_s?: number;
}

export interface TaskStalled {
  project_id: string;
  task_id: string;
  duration_s: number;
  reason: string;
}

export interface TaskUserInputRequired {
  project_id: string;
  task_id: string;
  prompt: string;
  options?: string[];
  input_type: "choice" | "text" | "confirm";
}

export interface MCPStatusChanged {
  name: string;
  status: "not_started" | "started" | "connected" | "error";
  description?: string;
  last_ping?: string | null;
  latency_ms?: number | null;
  fail_count?: number;
  error?: string | null;
  pid?: number | null;
  associated_exe?: string;
  associated_pid?: number | null;
  started_at?: string | null;
  test_endpoint?: string;
  command?: string;
  args?: string[];
}

export interface LogEntry {
  timestamp: string;
  level: "DEBUG" | "INFO" | "WARN" | "ERROR";
  module: string;
  project_id?: string;
  task_id?: string;
  message: string;
}

export interface AIToken {
  model: string;
  session_id: string;
  token: string;
  done?: boolean;
}

export interface AICompression {
  model: string;
  token_before: number;
  token_after: number;
  tags: string[];
  summary: string;
}

export interface AgentSkill {
  agent_name: string;
  task_id?: string;
  tags: string[];
  summary: string;
}

export interface HardwareStats {
  cpu: number;
  ram: { used: number; total: number };
  gpu?: { usage: number; model: string };
  vram?: { used: number; total: number };
  disk_io: "normal" | "high" | "critical";
}
