import { create } from "zustand";
import type { ChatMessage, ReferenceFile } from "@/types/chat";

interface AISession {
  messages: ChatMessage[];
  referenceFiles: ReferenceFile[];
}

interface AIState {
  activeModel: string;
  /** 每个 provider 当前选中的子模型 (如 qwen → "qwen-max") */
  selectedSubModel: Record<string, string>;
  sessions: Record<string, AISession>;
  streamingToken: string;
  thinkingEnabled: boolean;
  compressionStatus: {
    tokenUsed: number;
    threshold: number;
    lastCompression?: string;
  };

  setActiveModel: (model: string) => void;
  setSelectedSubModel: (providerId: string, subModel: string) => void;
  setThinkingEnabled: (v: boolean) => void;
  addMessage: (model: string, msg: Omit<ChatMessage, "id" | "created_at">) => void;
  appendStreamToken: (token: string) => void;
  clearStream: () => void;
  addReferenceFile: (model: string, file: ReferenceFile) => void;
  removeReferenceFile: (model: string, path: string) => void;
  updateCompression: (tokenUsed: number, threshold: number) => void;
}

export const useAIStore = create<AIState>((set) => ({
  activeModel: "qwen",
  selectedSubModel: {},
  sessions: {},
  streamingToken: "",
  thinkingEnabled: false,
  compressionStatus: { tokenUsed: 0, threshold: 131072 },

  setActiveModel: (model) => set({ activeModel: model }),
  setSelectedSubModel: (providerId, subModel) =>
    set((s) => ({
      selectedSubModel: { ...s.selectedSubModel, [providerId]: subModel },
    })),
  setThinkingEnabled: (v) => set({ thinkingEnabled: v }),
  addMessage: (model, msg) =>
    set((s) => {
      const session = s.sessions[model] ?? { messages: [], referenceFiles: [] };
      const full: ChatMessage = {
        id: Date.now(),
        created_at: new Date().toISOString(),
        ...msg,
      };
      return {
        sessions: {
          ...s.sessions,
          [model]: { ...session, messages: [...session.messages, full] },
        },
      };
    }),
  appendStreamToken: (token) =>
    set((s) => ({ streamingToken: s.streamingToken + token })),
  clearStream: () => set({ streamingToken: "" }),
  addReferenceFile: (model, file) =>
    set((s) => {
      const session = s.sessions[model] ?? { messages: [], referenceFiles: [] };
      return {
        sessions: {
          ...s.sessions,
          [model]: { ...session, referenceFiles: [...session.referenceFiles, file] },
        },
      };
    }),
  removeReferenceFile: (model, path) =>
    set((s) => {
      const session = s.sessions[model];
      if (!session) return s;
      return {
        sessions: {
          ...s.sessions,
          [model]: {
            ...session,
            referenceFiles: session.referenceFiles.filter((f) => f.path !== path),
          },
        },
      };
    }),
  updateCompression: (tokenUsed, threshold) =>
    set({ compressionStatus: { tokenUsed, threshold } }),
}));
