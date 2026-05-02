import { type ReactNode } from "react";
import { Sidebar } from "./Sidebar";
import { TopBar } from "./TopBar";
import { LogBar } from "../log-bar/LogBar";
import { AISidebar } from "../ai-sidebar/AISidebar";
import { useUIStore } from "@/stores/useUIStore";
import { useWebSocket } from "@/hooks/useWebSocket";

interface Props {
  children: ReactNode;
}

/**
 * 四区域布局壳:
 *   ┌──────┬──────────────────────┬──────────┐
 *   │      │       TopBar         │          │
 *   │ Side ├──────────────────────┤ AI Panel │
 *   │ bar  │       Content        │ (toggle) │
 *   │      ├──────────────────────┤          │
 *   │      │       LogBar         │          │
 *   └──────┴──────────────────────┴──────────┘
 */
export function AppShell({ children }: Props) {
  // 初始化全局 WebSocket
  useWebSocket();

  const sidebarExpanded = useUIStore((s) => s.sidebarExpanded);
  const aiPanelOpen = useUIStore((s) => s.aiPanelOpen);

  const sidebarW = sidebarExpanded ? "w-[200px]" : "w-16";
  const aiPanelW = aiPanelOpen ? "w-[360px]" : "w-0";

  return (
    <div className="flex h-screen w-screen overflow-hidden bg-zinc-950 text-zinc-100">
      {/* 左侧导航 */}
      <aside className={`${sidebarW} shrink-0 transition-all duration-200`}>
        <Sidebar />
      </aside>

      {/* 中间主区域 */}
      <div className="flex min-w-0 flex-1 flex-col">
        <TopBar />
        <main className="flex-1 overflow-y-auto">{children}</main>
        <LogBar />
      </div>

      {/* 右侧 AI 面板 */}
      <aside
        className={`${aiPanelW} shrink-0 overflow-hidden border-l border-zinc-800 transition-all duration-200`}
      >
        {aiPanelOpen && <AISidebar />}
      </aside>
    </div>
  );
}
