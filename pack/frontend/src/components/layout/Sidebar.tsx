import { useLocation, useNavigate } from "react-router-dom";
import {
  Home,
  ListTodo,
  Users,
  FileText,
  Settings,
  Info,
  User,
  PanelLeftClose,
  PanelLeftOpen,
} from "lucide-react";
import { useUIStore } from "@/stores/useUIStore";

const NAV_ITEMS = [
  { path: "/", icon: Home, label: "首页" },
  { path: "/tasks", icon: ListTodo, label: "任务" },
  { path: "/employees", icon: Users, label: "员工" },
  { path: "/documents", icon: FileText, label: "文档" },
  { path: "/settings", icon: Settings, label: "设置" },
  { path: "/version", icon: Info, label: "版本" },
  { path: "/user", icon: User, label: "用户" },
] as const;

export function Sidebar() {
  const expanded = useUIStore((s) => s.sidebarExpanded);
  const toggle = useUIStore((s) => s.toggleSidebar);
  const location = useLocation();
  const navigate = useNavigate();

  return (
    <nav className="flex h-full flex-col border-r border-zinc-800 bg-zinc-900/60">
      {/* 折叠按钮 */}
      <button
        onClick={toggle}
        className="flex h-12 items-center justify-center text-zinc-400 hover:text-zinc-100"
        aria-label={expanded ? "收起侧栏" : "展开侧栏"}
      >
        {expanded ? <PanelLeftClose size={18} /> : <PanelLeftOpen size={18} />}
      </button>

      {/* 导航项 */}
      <ul className="flex-1 space-y-1 px-2">
        {NAV_ITEMS.map(({ path, icon: Icon, label }) => {
          const active = location.pathname === path;
          return (
            <li key={path}>
              <button
                onClick={() => navigate(path)}
                className={`flex w-full items-center gap-3 rounded-lg px-3 py-2 text-sm transition-colors ${
                  active
                    ? "bg-blue-600/20 text-blue-400"
                    : "text-zinc-400 hover:bg-zinc-800 hover:text-zinc-100"
                }`}
                aria-current={active ? "page" : undefined}
              >
                <Icon size={18} className="shrink-0" />
                {expanded && <span className="truncate">{label}</span>}
              </button>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}
