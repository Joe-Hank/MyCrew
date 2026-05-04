import { useUIStore } from "@/stores/useUIStore";
import { useAIStore } from "@/stores/useAIStore";
import { AI_PROVIDERS } from "@/types/chat";
import { AISidebar } from "../ai-sidebar/AISidebar";

/**
 * 右侧 AI 区域: 可展开对话窗口 + Logo 纵列
 *
 * ┌───────────┬──────┐
 * │           │      │
 * │  AI 对话   │ [CC] │
 * │   窗口     │[GPT] │
 * │  (可折叠)  │[Qwen]│
 * │           │[GLM] │
 * │           │ [DS] │
 * └───────────┴──────┘
 */
export function AISidebarShell({ open }: { open: boolean }) {
  const activeModel = useAIStore((s) => s.activeModel);
  const setActiveModel = useAIStore((s) => s.setActiveModel);
  const toggleAIPanel = useUIStore((s) => s.toggleAIPanel);

  return (
    <div className="flex shrink-0">
      {/* 展开的对话窗口 */}
      {open && (
        <div className="flex w-[360px] flex-col border-l border-zinc-800 bg-zinc-950">
          <AISidebar />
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
