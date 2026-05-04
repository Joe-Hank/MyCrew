export type TaskStatus =
  | "pending"
  | "executing"
  | "completed"
  | "failed"
  | "skipped"
  | "paused"
  | "stalled";

export interface TaskDetail {
  id: string;
  project_id: string;
  agent: string;
  crew: string;
  description: string;
  status: TaskStatus;
  model: string;
  mcps: MCPRef[];
  deliverables: DeliverableStatus[];
  duration_s: number;
  thinking_enabled: boolean;
}

export interface MCPRef {
  name: string;
  status: "connected" | "disconnected";
}

export interface DeliverableStatus {
  path: string;
  type: string;
  status: "pending" | "generating" | "done" | "failed";
}

export interface TaskLiveOutput {
  task_id: string;
  lines: string[];
  thinking_lines?: string[];
}
