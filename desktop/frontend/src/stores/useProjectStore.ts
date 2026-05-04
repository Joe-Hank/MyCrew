import { create } from "zustand";
import type { ProjectSummary } from "@/types/project";

interface ProjectState {
  projects: ProjectSummary[];
  activeProjectId: string | null;

  setProjects: (projects: ProjectSummary[]) => void;
  updateProject: (id: string, partial: Partial<ProjectSummary>) => void;
  setActiveProject: (id: string | null) => void;
  addProject: (project: ProjectSummary) => void;
}

export const useProjectStore = create<ProjectState>((set) => ({
  projects: [],
  activeProjectId: null,

  setProjects: (projects) => set({ projects }),
  updateProject: (id, partial) =>
    set((s) => {
      const exists = s.projects.some((p) => p.id === id);
      if (exists) {
        return {
          projects: s.projects.map((p) => (p.id === id ? { ...p, ...partial } : p)),
        };
      }
      // 项目不在 store 中（刚创建），自动添加
      return {
        projects: [
          ...s.projects,
          {
            id,
            name: id,
            instruction_file: "",
            state: "INIT" as const,
            task_completed: 0,
            task_total: 0,
            started_at: new Date().toISOString(),
            ...partial,
          },
        ],
      };
    }),
  setActiveProject: (id) => set({ activeProjectId: id }),
  addProject: (project) =>
    set((s) => ({ projects: [...s.projects, project] })),
}));
