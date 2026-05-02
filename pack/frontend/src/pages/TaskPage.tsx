import { useState, useMemo } from "react";
import { useTaskStore } from "@/stores/useTaskStore";
// useProjectStore reserved for future project-scoped task filtering
import { StatusDot } from "@/components/common/StatusDot";
import { ProgressFraction } from "@/components/common/ProgressFraction";
import type { TaskDetail } from "@/types/task";

/**
 * 任务管理页
 * 左栏: 任务 DAG 列表  |  右栏: 任务详情 + 实时输出
 */
export function TaskPage() {
  const tasks = useTaskStore((s) => s.tasks);
  const liveOutput = useTaskStore((s) => s.liveOutput);
  const progress = useTaskStore((s) => s.progress);
  const [selectedId, setSelectedId] = useState<string | null>(null);

  const taskList = useMemo(() => Object.values(tasks) as TaskDetail[], [tasks]);
  const selected = selectedId ? tasks[selectedId] : null;
  const output = selectedId ? liveOutput[selectedId] ?? "" : "";

  return (
    <div className="flex h-full">
      {/* 左栏: 任务列表 */}
      <div className="w-72 shrink-0 overflow-y-auto border-r border-zinc-800 bg-zinc-900/30">
        {/* 进度头 */}
        <div className="sticky top-0 z-10 border-b border-zinc-800 bg-zinc-900/80 px-4 py-3 backdrop-blur">
          <div className="flex items-center justify-between">
            <span className="text-sm font-medium text-zinc-300">任务列表</span>
            <ProgressFraction completed={progress.completed} total={progress.total} />
          </div>
        </div>

        {taskList.length === 0 ? (
          <div className="px-4 py-8 text-center text-xs text-zinc-600">
            暂无任务 — 创建项目后自动生成
          </div>
        ) : (
          <ul className="space-y-0.5 p-2">
            {taskList.map((t) => (
              <li key={t.id}>
                <button
                  onClick={() => setSelectedId(t.id)}
                  className={`flex w-full items-center gap-2 rounded-lg px-3 py-2 text-left text-sm transition-colors ${
                    selectedId === t.id
                      ? "bg-blue-600/15 text-blue-300"
                      : "text-zinc-400 hover:bg-zinc-800 hover:text-zinc-200"
                  }`}
                >
                  <StatusDot status={t.status} />
                  <div className="min-w-0 flex-1">
                    <div className="truncate">{t.description || t.id}</div>
                    <div className="mt-0.5 text-xs text-zinc-600">
                      {t.agent} · {t.crew}
                    </div>
                  </div>
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>

      {/* 右栏: 详情 */}
      <div className="flex min-w-0 flex-1 flex-col">
        {selected ? (
          <>
            {/* 任务头 */}
            <div className="border-b border-zinc-800 px-6 py-4">
              <div className="flex items-center gap-3">
                <StatusDot status={selected.status} size="md" />
                <div>
                  <h2 className="text-base font-semibold text-zinc-100">
                    {selected.description || selected.id}
                  </h2>
                  <div className="mt-1 flex gap-3 text-xs text-zinc-500">
                    <span>Agent: {selected.agent}</span>
                    <span>Crew: {selected.crew}</span>
                    <span>Model: {selected.model}</span>
                    {selected.duration_s > 0 && <span>{selected.duration_s}s</span>}
                  </div>
                </div>
              </div>
            </div>

            {/* MCP + 交付物 */}
            <div className="flex gap-6 border-b border-zinc-800 px-6 py-3">
              {/* MCP */}
              <div>
                <div className="mb-1 text-xs font-medium text-zinc-500">MCP</div>
                <div className="flex flex-wrap gap-1.5">
                  {selected.mcps.map((m) => (
                    <span
                      key={m.name}
                      className={`rounded px-2 py-0.5 text-xs ${
                        m.status === "connected"
                          ? "bg-green-900/30 text-green-400"
                          : "bg-red-900/30 text-red-400"
                      }`}
                    >
                      {m.name}
                    </span>
                  ))}
                  {selected.mcps.length === 0 && (
                    <span className="text-xs text-zinc-600">无</span>
                  )}
                </div>
              </div>
              {/* 交付物 */}
              <div>
                <div className="mb-1 text-xs font-medium text-zinc-500">交付物</div>
                <div className="flex flex-wrap gap-1.5">
                  {selected.deliverables.map((d) => (
                    <span
                      key={d.path}
                      className={`rounded px-2 py-0.5 text-xs ${
                        d.status === "done"
                          ? "bg-green-900/30 text-green-400"
                          : d.status === "generating"
                            ? "bg-blue-900/30 text-blue-400"
                            : d.status === "failed"
                              ? "bg-red-900/30 text-red-400"
                              : "bg-zinc-800 text-zinc-500"
                      }`}
                    >
                      {d.path.split("/").pop()}
                    </span>
                  ))}
                  {selected.deliverables.length === 0 && (
                    <span className="text-xs text-zinc-600">无</span>
                  )}
                </div>
              </div>
            </div>

            {/* 实时输出 */}
            <div className="flex-1 overflow-y-auto bg-zinc-950 p-4">
              <pre className="whitespace-pre-wrap font-mono text-xs leading-5 text-zinc-400">
                {output || "等待输出..."}
              </pre>
            </div>
          </>
        ) : (
          <div className="flex flex-1 items-center justify-center text-sm text-zinc-600">
            选择左侧任务查看详情
          </div>
        )}
      </div>
    </div>
  );
}
