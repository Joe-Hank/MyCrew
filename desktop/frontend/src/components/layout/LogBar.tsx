import { useUIStore } from "@/stores/useUIStore";
import { useLogStore } from "@/stores/useLogStore";
import { ChevronUp, ChevronDown } from "lucide-react";

/**
 * 底部日志条
 * 收起: 单行 32px，显示最新一条日志
 * 展开: 可拖拽面板，日志流 + 过滤器
 *
 * TODO: 实现展开面板 (ExpandedPanel)、拖拽调高、过滤器、虚拟滚动
 */
export function LogBar() {
  const bottomPanelHeight = useUIStore((s) => s.bottomPanelHeight);
  const toggleLogPanel = useUIStore((s) => s.toggleLogPanel);
  const latestEntry = useLogStore((s) => s.latestEntry);

  const collapsed = bottomPanelHeight <= 32;

  if (collapsed) {
    return (
      <div className="flex h-8 items-center border-t border-zinc-800 bg-zinc-950 px-4 text-xs text-zinc-500">
        <span className="mr-2 text-blue-400">▸</span>
        {latestEntry ? (
          <span>
            [{latestEntry.timestamp}] {latestEntry.module} | {latestEntry.message}
          </span>
        ) : (
          <span>等待日志...</span>
        )}
        <button
          onClick={toggleLogPanel}
          className="ml-auto flex items-center gap-1 text-zinc-600 hover:text-zinc-300"
        >
          <ChevronUp size={14} />
          <span>展开</span>
        </button>
      </div>
    );
  }

  // 展开状态
  return (
    <div
      className="border-t border-zinc-800 bg-zinc-950"
      style={{ height: bottomPanelHeight }}
    >
      {/* 拖拽手柄 */}
      <div className="resize-handle w-full bg-zinc-800" />

      {/* 头部: 过滤器 + 收起按钮 */}
      <div className="flex h-8 items-center justify-between border-b border-zinc-800 px-4 text-xs">
        <div className="flex items-center gap-3 text-zinc-400">
          <span className="text-zinc-200">日志</span>
          {/* TODO: 过滤器下拉 */}
          <span>[全部 ▾]</span>
          <span>[INFO+ ▾]</span>
        </div>
        <button
          onClick={toggleLogPanel}
          className="flex items-center gap-1 text-zinc-600 hover:text-zinc-300"
        >
          <ChevronDown size={14} />
          <span>收起</span>
        </button>
      </div>

      {/* 日志内容区 */}
      <div className="virtual-scroll-container flex-1 p-2 font-mono text-xs text-zinc-400">
        {/* TODO: 虚拟滚动日志列表 */}
        <p className="text-zinc-600">日志面板待实现...</p>
      </div>
    </div>
  );
}
