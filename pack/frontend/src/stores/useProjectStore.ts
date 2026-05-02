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
    set((s) => ({
      projects: s.projects.map((p) => (p.id === id ? { ...p, ...partial } : p)),
    })),
  setActiveProject: (id) => set({ activeProjectId: id }),
  addProject: (project) =>
    set((s) => ({ projects: [...s.projects, project] })),
}));
