import type { LogEntry as LogEntryType } from "@/types/events";

const LEVEL_COLOR: Record<string, string> = {
  DEBUG: "text-zinc-500",
  INFO: "text-blue-400",
  WARN: "text-yellow-400",
  ERROR: "text-red-400",
};

interface Props {
  entry: LogEntryType;
}

export function LogEntry({ entry }: Props) {
  const color = LEVEL_COLOR[entry.level] ?? "text-zinc-400";
  const time = entry.timestamp.split("T")[1]?.slice(0, 8) ?? entry.timestamp;

  return (
    <div className="flex gap-2 py-0.5 font-mono text-xs leading-5">
      <span className="shrink-0 text-zinc-600">{time}</span>
      <span className={`w-12 shrink-0 ${color}`}>{entry.level}</span>
      <span className="shrink-0 text-zinc-500">{entry.module}</span>
      <span className="min-w-0 flex-1 break-all text-zinc-300">{entry.message}</span>
    </div>
  );
}
