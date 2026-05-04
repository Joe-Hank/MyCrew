import { create } from "zustand";
import type { TaskDetail } from "@/types/task";
import type { DAGLayout } from "@/types/project";

export interface PendingInput {
  requestId: string;
  projectId: string;
  prompt: string;
  inputType: "choice" | "text" | "confirm";
  options: string[];
}

interface TaskState {
  tasks: Record<string, TaskDetail>;
  liveOutput: Record<string, string>;
  dagLayout: DAGLayout | null;
  progress: { completed: number; total: number };
  pendingInput: PendingInput | null;

  setTasks: (tasks: Record<string, TaskDetail>) => void;
  updateTask: (id: string, partial: Partial<TaskDetail>) => void;
  appendOutput: (taskId: string, text: string) => void;
  setDAGLayout: (layout: DAGLayout | null) => void;
  setProgress: (completed: number, total: number) => void;
  setPendingInput: (input: PendingInput | null) => void;
}

export const useTaskStore = create<TaskState>((set) => ({
  tasks: {},
  liveOutput: {},
  dagLayout: null,
  progress: { completed: 0, total: 0 },
  pendingInput: null,

  setTasks: (tasks) => set({ tasks }),
  updateTask: (id, partial) =>
    set((s) => ({
      tasks: { ...s.tasks, [id]: { ...s.tasks[id], ...partial } },
    })),
  appendOutput: (taskId, text) =>
    set((s) => ({
      liveOutput: {
        ...s.liveOutput,
        [taskId]: (s.liveOutput[taskId] ?? "") + text,
      },
    })),
  setDAGLayout: (layout) => set({ dagLayout: layout }),
  setProgress: (completed, total) => set({ progress: { completed, total } }),
  setPendingInput: (input) => set({ pendingInput: input }),
}));
