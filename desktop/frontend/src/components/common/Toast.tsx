import { useEffect, useState } from "react";
import { CheckCircle, AlertTriangle, XCircle, Info, X } from "lucide-react";

type Level = "success" | "warning" | "error" | "info";

interface ToastItem {
  id: number;
  level: Level;
  message: string;
}

let nextId = 0;
let addFn: ((item: ToastItem) => void) | null = null;

/** 全局调用: showToast("success", "保存成功") */
export function showToast(level: Level, message: string) {
  addFn?.({ id: nextId++, level, message });
}

const ICON: Record<Level, typeof Info> = {
  success: CheckCircle,
  warning: AlertTriangle,
  error: XCircle,
  info: Info,
};

const BG: Record<Level, string> = {
  success: "border-green-600/40 bg-green-950/80",
  warning: "border-yellow-600/40 bg-yellow-950/80",
  error: "border-red-600/40 bg-red-950/80",
  info: "border-blue-600/40 bg-blue-950/80",
};

export function ToastContainer() {
  const [items, setItems] = useState<ToastItem[]>([]);

  useEffect(() => {
    addFn = (item) => setItems((prev) => [...prev, item]);
    return () => { addFn = null; };
  }, []);

  const remove = (id: number) =>
    setItems((prev) => prev.filter((t) => t.id !== id));

  useEffect(() => {
    if (items.length === 0) return;
    const timer = setTimeout(() => remove(items[0].id), 4000);
    return () => clearTimeout(timer);
  }, [items]);

  return (
    <div className="pointer-events-none fixed right-4 top-4 z-50 flex flex-col gap-2">
      {items.map((t) => {
        const Icon = ICON[t.level];
        return (
          <div
            key={t.id}
            className={`pointer-events-auto flex items-center gap-2 rounded-lg border px-4 py-2.5 text-sm shadow-lg ${BG[t.level]}`}
          >
            <Icon size={16} className="shrink-0" />
            <span className="flex-1">{t.message}</span>
            <button
              onClick={() => remove(t.id)}
              className="shrink-0 text-zinc-400 hover:text-zinc-100"
              aria-label="关闭"
            >
              <X size={14} />
            </button>
          </div>
        );
      })}
    </div>
  );
}
