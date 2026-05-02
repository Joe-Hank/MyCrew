import { useUIStore } from "@/stores/useUIStore";
import { useAIStore } from "@/stores/useAIStore";
import { AI_PROVIDERS } from "@/types/chat";

/**
 * 右侧 AI 区域: Logo 纵列 + 可展开对话窗口
 *
 * ┌───────────┬──────┐
 * │           │      │
 * │  AI 对话   │ [CC] │
 * │   窗口     │[GPT] │
 * │  (可折叠)  │[Qwen]│
 * │           │[GLM] │
 * │           │ [DS] │
 * └───────────┴──────┘
 *
 * TODO: 实现 ChatPanel 组件
 */
export function AISidebarShell({ open }: { open: boolean }) {
  const activeModel = useAIStore((s) => s.activeModel);
  const setActiveModel = useAIStore((s) => s.setActiveModel);
  const toggleAIPanel = useUIStore((s) => s.toggleAIPanel);

  return (
    <div className="flex">
      {/* 展开的对话窗口 */}
      {open && (
        <div className="flex w-[360px] flex-col border-l border-zinc-800 bg-zinc-950">
          <div className="flex h-12 items-center justify-between border-b border-zinc-800 px-4">
            <span className="text-sm font-medium text-zinc-200">AI 对话</span>
            <button
              onClick={toggleAIPanel}
              className="text-xs text-zinc-500 hover:text-zinc-300"
            >
              关闭
            </button>
          </div>
          {/* TODO: ChatPanel 组件 */}
          <div className="flex flex-1 items-center justify-center text-sm text-zinc-600">
            对话面板待实现
          </div>
        </div>
      )}

      {/* Logo 纵列 (始终可见) */}
      <div className="flex w-12 flex-col items-center gap-2 border-l border-zinc-800 bg-zinc-950 pt-3">
        {AI_PROVIDERS.map((provider) => (
          <button
            key={provider.id}
            onClick={() => {
              setActiveModel(provider.id);
              if (!open) toggleAIPanel();
            }}
            className={`flex h-9 w-9 items-center justify-center rounded-lg text-xs font-bold transition-colors ${
              activeModel === provider.id
                ? "bg-blue-600/30 text-blue-400 ring-1 ring-blue-500/50"
                : "text-zinc-500 hover:bg-zinc-800 hover:text-zinc-300"
            }`}
            title={provider.name}
          >
            {provider.icon}
          </button>
        ))}
      </div>
    </div>
  );
}
