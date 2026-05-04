import { create } from "zustand";
import type { AgentConfig, CrewConfig, SkillRecord } from "@/types/agent";

interface AgentState {
  agents: AgentConfig[];
  crews: CrewConfig[];
  skillPool: Record<string, SkillRecord[]>;

  setAgents: (agents: AgentConfig[]) => void;
  setCrews: (crews: CrewConfig[]) => void;
  updateAgent: (key: string, partial: Partial<AgentConfig>) => void;
  addSkill: (agentName: string, skill: SkillRecord) => void;
}

export const useAgentStore = create<AgentState>((set) => ({
  agents: [],
  crews: [],
  skillPool: {},

  setAgents: (agents) => set({ agents }),
  setCrews: (crews) => set({ crews }),
  updateAgent: (key, partial) =>
    set((s) => ({
      agents: s.agents.map((a) => (a.key === key ? { ...a, ...partial } : a)),
    })),
  addSkill: (agentName, skill) =>
    set((s) => ({
      skillPool: {
        ...s.skillPool,
        [agentName]: [...(s.skillPool[agentName] ?? []), skill],
      },
    })),
}));
