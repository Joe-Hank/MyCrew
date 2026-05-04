export type ProjectState =
  | "INIT"
  | "PLANNING"
  | "REVIEW"
  | "EXECUTING"
  | "FINAL_QA"
  | "PAUSED_ENV"
  | "PAUSED_MANUAL"
  | "SHUTTING"
  | "COMPLETE"
  | "ERROR";

export interface ProjectSummary {
  id: string;
  name: string;
  instruction_file: string;
  state: ProjectState;
  task_completed: number;
  task_total: number;
  started_at: string;
  finished_at?: string;
  output_dir?: string;
}

export interface PRDTask {
  id: string;
  agent: string;
  crew: string;
  description: string;
  deliverables: Deliverable[];
  depends_on: string[];
}

export interface Deliverable {
  path: string;
  type: string;
  status: "pending" | "generating" | "done" | "failed";
}

export interface DAGLayout {
  nodes: DAGNode[];
  edges: DAGEdge[];
  groups: ConcurrencyGroup[];
}

export interface DAGNode {
  id: string;
  title: string;
  agent: string;
  status: string;
  layer: number;
  description?: string;
  deliverables?: { path: string; type: string }[];
  constraints?: string[];
}

export interface DAGEdge {
  from: string;
  to: string;
}

export interface ConcurrencyGroup {
  layer: number;
  task_ids: string[];
  concurrent: boolean;
}
