import { ChevronUp, ChevronDown, Trash2, Pause, Play } from "lucide-react";
import { useUIStore } from "@/stores/useUIStore";
import { useLogStore } from "@/stores/useLogStore";
import { LogEntry } from "./LogEntry";
import { useRef, useEffect } from "react";

/**
 * 底部日志面板 — 收起时显示最新一条，展开时显示完整日志列表
 */
export function LogBar() {
  const height = useUIStore((s) => s.bottomPanelHeight);
  const toggle = useUIStore((s) => s.toggleLogPanel);
  const entries = useLogStore((s) => s.entries);
  const latest = useLogStore((s) => s.latestEntry);
  const paused = useLogStore((s) => s.paused);
  const togglePause = useLogStore((s) => s.togglePause);
  const clear = useLogStore((s) => s.clear);
  const listRef = useRef<HTMLDivElement>(null);

  const collapsed = height <= 32;

  // 自动滚动到底部
  useEffect(() => {
    if (!paused && listRef.current) {
      listRef.current.scrollTop = listRef.current.scrollHeight;
    }
  }, [entries.length, paused]);

  return (
    <div
      className="shrink-0 border-t border-zinc-800 bg-zinc-900/60"
      style={{ height }}
    >
      {/* 标题栏 — 始终可见 */}
      <div className="flex h-8 items-center justify-between px-3">
        <button
          onClick={toggle}
          className="flex items-center gap-1.5 text-xs text-zinc-400 hover:text-zinc-100"
        >
          {collapsed ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
          <span>日志</span>
          {collapsed && latest && (
            <span className="ml-2 truncate text-zinc-500">
              [{latest.level}] {latest.message}
            </span>
          )}
        </button>

        {!collapsed && (
          <div className="flex items-center gap-1">
            <button
              onClick={togglePause}
              className="rounded p-1 text-zinc-500 hover:bg-zinc-800 hover:text-zinc-300"
              aria-label={paused ? "继续" : "暂停"}
            >
              {paused ? <Play size={12} /> : <Pause size={12} />}
            </button>
            <button
              onClick={clear}
              className="rounded p-1 text-zinc-500 hover:bg-zinc-800 hover:text-zinc-300"
              aria-label="清空日志"
            >
              <Trash2 size={12} />
            </button>
          </div>
        )}
      </div>

      {/* 日志列表 */}
      {!collapsed && (
        <div
          ref={listRef}
          className="virtual-scroll-container px-3 pb-2"
          style={{ height: height - 32 }}
        >
          {entries.length === 0 ? (
            <div className="py-4 text-center text-xs text-zinc-600">暂无日志</div>
          ) : (
            entries.map((entry, i) => <LogEntry key={i} entry={entry} />)
          )}
        </div>
      )}
    </div>
  );
}
