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

/**
 * 硬编码的 fallback 列表 — 仅在后端 llm_providers.yaml 加载前使用。
 * 真实数据来自 useLLMStore.providers (从后端 /api/config/llm-providers 加载)。
 */
export const AI_PROVIDERS_FALLBACK: AIProvider[] = [
  { id: "qwen", name: "Qwen", icon: "Qw", models: ["qwen-plus", "qwen-max", "qwen-turbo", "qwen-coder-plus"], default_model: "qwen-plus" },
  { id: "claude", name: "Claude", icon: "CC", models: ["claude-sonnet-4-20250514"], default_model: "claude-sonnet-4-20250514" },
  { id: "gpt", name: "GPT", icon: "GPT", models: ["gpt-4o", "gpt-4o-mini"], default_model: "gpt-4o" },
  { id: "deepseek", name: "DeepSeek", icon: "DS", models: ["deepseek-chat", "deepseek-reasoner"], default_model: "deepseek-chat" },
];

/** @deprecated 使用 useLLMStore.providers 代替 */
export const AI_PROVIDERS = AI_PROVIDERS_FALLBACK;
