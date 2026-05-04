import { Bot, Bell } from "lucide-react";
import { useUIStore } from "@/stores/useUIStore";
import { useProjectStore } from "@/stores/useProjectStore";
import { ProgressFraction } from "../common/ProgressFraction";
import { StatusDot } from "../common/StatusDot";

/**
 * 顶部栏: 项目状态 + 进度 + AI 面板开关 + 通知
 */
export function TopBar() {
  const toggleAI = useUIStore((s) => s.toggleAIPanel);
  const aiOpen = useUIStore((s) => s.aiPanelOpen);
  const activeId = useProjectStore((s) => s.activeProjectId);
  const projects = useProjectStore((s) => s.projects);
  const active = projects.find((p) => p.id === activeId);

  return (
    <header className="flex h-12 shrink-0 items-center justify-between border-b border-zinc-800 bg-zinc-900/40 px-4">
      {/* 左: 项目状态 */}
      <div className="flex items-center gap-3 text-sm">
        {active ? (
          <>
            <StatusDot status={active.state} />
            <span className="font-medium text-zinc-200">{active.name}</span>
            <ProgressFraction
              completed={active.task_completed}
              total={active.task_total}
            />
          </>
        ) : (
          <span className="text-zinc-500">无活跃项目</span>
        )}
      </div>

      {/* 右: 操作按钮 */}
      <div className="flex items-center gap-2">
        <button
          className="rounded-md p-2 text-zinc-400 hover:bg-zinc-800 hover:text-zinc-100"
          aria-label="通知"
        >
          <Bell size={16} />
        </button>
        <button
          onClick={toggleAI}
          className={`rounded-md p-2 transition-colors ${
            aiOpen
              ? "bg-blue-600/20 text-blue-400"
              : "text-zinc-400 hover:bg-zinc-800 hover:text-zinc-100"
          }`}
          aria-label={aiOpen ? "关闭 AI 面板" : "打开 AI 面板"}
        >
          <Bot size={16} />
        </button>
      </div>
    </header>
  );
}
