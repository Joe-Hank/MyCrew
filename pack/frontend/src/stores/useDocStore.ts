import { create } from "zustand";

export interface DocFile {
  path: string;
  name: string;
  is_dir: boolean;
  children?: DocFile[];
  size?: number;
  modified?: string;
}

interface DocState {
  files: DocFile[];
  activeFile: string | null;
  filters: {
    category: "all" | "logs" | "qa" | "prd" | "agent_output";
  };

  setFiles: (files: DocFile[]) => void;
  setActiveFile: (path: string | null) => void;
  setCategory: (cat: DocState["filters"]["category"]) => void;
}

export const useDocStore = create<DocState>((set) => ({
  files: [],
  activeFile: null,
  filters: { category: "all" },

  setFiles: (files) => set({ files }),
  setActiveFile: (path) => set({ activeFile: path }),
  setCategory: (category) => set({ filters: { category } }),
}));
