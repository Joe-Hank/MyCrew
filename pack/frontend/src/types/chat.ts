export interface ChatSession {
  id: string;
  model: string;
  source: "ai_sidebar" | "agent_chat";
  title: string;
  reference_files: ReferenceFile[];
  messages: ChatMessage[];
  token_used: number;
  token_limit: number;
  thinking_enabled: boolean;
  created_at: string;
}

export interface ChatMessage {
  id: number;
  role: "user" | "assistant" | "system";
  content: string;
  token_count?: number;
  created_at: string;
}

export interface ReferenceFile {
  path: string;
  name: string;
  size_bytes: number;
}

export type AIProvider = {
  id: string;
  name: string;
  icon: string;
  models: string[];
  default_model: string;
};

export const AI_PROVIDERS: AIProvider[] = [
  { id: "claude", name: "Claude", icon: "CC", models: ["claude-sonnet-4-6"], default_model: "claude-sonnet-4-6" },
  { id: "gpt", name: "GPT", icon: "GPT", models: ["gpt-4o", "gpt-4o-mini"], default_model: "gpt-4o" },
  { id: "qwen", name: "Qwen", icon: "Qwen", models: ["qwen-max", "qwen-plus"], default_model: "qwen-max" },
  { id: "glm", name: "GLM", icon: "GLM", models: ["glm-4-plus", "glm-4-flash"], default_model: "glm-4-plus" },
  { id: "deepseek", name: "DeepSeek", icon: "DS", models: ["deepseek-chat", "deepseek-reasoner"], default_model: "deepseek-chat" },
];
