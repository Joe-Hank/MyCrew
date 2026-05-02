import type { ProjectState } from "@/types/project";
import type { TaskStatus } from "@/types/task";

type Status = ProjectState | TaskStatus | string;

const COLOR_MAP: Record<string, string> = {
  // Project states
  EXECUTING: "bg-blue-500 animate-pulse-dot",
  PLANNING: "bg-yellow-500 animate-pulse-dot",
  REVIEW: "bg-yellow-500",
  COMPLETE: "bg-green-500",
  ERROR: "bg-red-500",
  PAUSED_ENV: "bg-orange-500",
  PAUSED_MANUAL: "bg-orange-500",
  SHUTTING: "bg-zinc-400",
  INIT: "bg-zinc-500",
  FINAL_QA: "bg-purple-500 animate-pulse-dot",
  // Task statuses
  executing: "bg-blue-500 animate-pulse-dot",
  completed: "bg-green-500",
  failed: "bg-red-500",
  pending: "bg-zinc-500",
  skipped: "bg-zinc-400",
  paused: "bg-orange-500",
  stalled: "bg-red-400 animate-pulse-dot",
};

interface Props {
  status: Status;
  size?: "sm" | "md";
}

export function StatusDot({ status, size = "sm" }: Props) {
  const color = COLOR_MAP[status] ?? "bg-zinc-600";
  const dim = size === "sm" ? "h-2 w-2" : "h-3 w-3";

  return (
    <span
      className={`inline-block shrink-0 rounded-full ${dim} ${color}`}
      role="status"
      aria-label={status}
    />
  );
}
