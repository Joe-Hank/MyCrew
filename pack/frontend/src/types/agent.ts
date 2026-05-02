export interface AgentConfig {
  key: string;
  name: string;
  role: string;
  goal: string;
  backstory: string;
  model: string;
  tools_preset: string;
  mcps: string[];
  constraints: string[];
  available: boolean;
  unavailable_reason?: string;
}

export interface CrewConfig {
  key: string;
  name: string;
  agents: string[];
  process_type: "sequential" | "hierarchical";
  task_count: number;
}

export interface SkillRecord {
  id: number;
  agent_name: string;
  task_id?: string;
  tags: string[];
  summary: string;
  token_before: number;
  token_after: number;
  created_at: string;
}
