/** MCP 三态状态 */
export type MCPStatus =
  | "not_started"   // 服务进程未启动
  | "started"       // 服务进程已启动, 协议未确认
  | "connected"     // 服务进程已启动 且 协议握手成功
  | "error";        // 出错

export interface MCPConnection {
  name: string;
  status: MCPStatus;
  description: string;
  last_ping: string | null;
  latency_ms: number | null;
  fail_count: number;
  error: string | null;
  pid: number | null;
  associated_exe: string;
  associated_pid: number | null;
  started_at: string | null;
  test_endpoint: string;
  command: string;
  args: string[];
}

export interface MCPTestResult {
  name: string;
  server_alive: boolean;
  protocol_ok: boolean;
  latency_ms: number | null;
  error: string | null;
}

export interface MCPTool {
  name: string;
  description: string;
}
