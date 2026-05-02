export type MCPStatus =
  | "connected"
  | "disconnected"
  | "reconnecting"
  | "error"
  | "unconfigured";

export interface MCPConnection {
  name: string;
  status: MCPStatus;
  latency_ms?: number;
  tool_count?: number;
  keep_alive: boolean;
  last_heartbeat?: string;
  last_error?: string;
}

export interface MCPTool {
  name: string;
  description: string;
}
