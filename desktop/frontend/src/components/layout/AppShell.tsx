import { type ReactNode, useEffect } from "react";
import { Sidebar } from "./Sidebar";
import { TopBar } from "./TopBar";
import { LogBar } from "../log-bar/LogBar";
import { AISidebarShell } from "./AISidebarShell";
import { useUIStore } from "@/stores/useUIStore";
import { useWebSocket } from "@/hooks/useWebSocket";
import { useLLMStore } from "@/stores/useLLMStore";

interface Props {
  children: ReactNode;
}

/**
 * 四区域布局壳:
 *   ┌──────┬──────────────────────┬────────────┬────┐
 *   │      │       TopBar         │            │    │
 *   │ Side ├──────────────────────┤  AI Panel  │Icon│
 *   │ bar  │       Content        │  (toggle)  │Bar │
 *   │      ├──────────────────────┤            │    │
 *   │      │       LogBar         │            │    │
 *   └──────┴──────────────────────┴────────────┴────┘
 */
export function AppShell({ children }: Props) {
  useWebSocket();

  // 初始化加载 LLM providers 配置
  const fetchProviders = useLLMStore((s) => s.fetchProviders);
  useEffect(() => { fetchProviders(); }, [fetchProviders]);

  const sidebarExpanded = useUIStore((s) => s.sidebarExpanded);
  const aiPanelOpen = useUIStore((s) => s.aiPanelOpen);

  const sidebarW = sidebarExpanded ? "w-[200px]" : "w-16";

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

      {/* 右侧 AI 面板 (图标条 + 可展开对话窗口) */}
      <AISidebarShell open={aiPanelOpen} />
    </div>
  );
}
