import { create } from "zustand";
import type { AIProvider } from "@/types/chat";

const API = `http://${window.location.hostname}:18321/api`;

interface LLMState {
  providers: AIProvider[];
  loaded: boolean;

  fetchProviders: () => Promise<void>;
  setProviders: (providers: AIProvider[]) => void;
  updateProviders: (providers: AIProvider[]) => Promise<void>;

  /** 根据 model 字符串找到所属 provider id */
  findProvider: (model: string) => string;
  /** 获取某个 provider 的所有 model */
  getModels: (providerId: string) => string[];
}

export const useLLMStore = create<LLMState>((set, get) => ({
  providers: [],
  loaded: false,

  fetchProviders: async () => {
    try {
      const r = await fetch(`${API}/config/llm-providers`);
      const d = await r.json();
      if (d.ok && d.data?.providers) {
        set({ providers: d.data.providers, loaded: true });
      }
    } catch {
      /* ignore */
    }
  },

  setProviders: (providers) => set({ providers, loaded: true }),

  updateProviders: async (providers) => {
    set({ providers });
    try {
      await fetch(`${API}/config/llm-providers`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ providers }),
      });
    } catch {
      /* ignore */
    }
  },

  findProvider: (model) => {
    const { providers } = get();
    for (const p of providers) {
      if (p.models.includes(model)) return p.id;
    }
    // 尝试前缀匹配
    const prefix = model.split("-")[0];
    const match = providers.find((p) => p.id === prefix);
    if (match) return match.id;
    return providers[0]?.id ?? "qwen";
  },

  getModels: (providerId) => {
    const { providers } = get();
    return providers.find((p) => p.id === providerId)?.models ?? [];
  },
}));
