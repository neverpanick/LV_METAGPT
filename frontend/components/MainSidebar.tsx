"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Home, History, Bot, Plug, Settings as SettingsIcon } from "lucide-react";
import { cn } from "@/lib/utils";

const APP_VERSION = "v0.1.0";

interface NavItem {
  label: string;
  href: string;
  icon: typeof Home;
  match: (path: string) => boolean;
}

const NAV: NavItem[] = [
  { label: "Home",         href: "/",             icon: Home,         match: (p) => p === "/" },
  { label: "History",      href: "/history",      icon: History,      match: (p) => p.startsWith("/history") },
  { label: "Agents",       href: "/agents",       icon: Bot,          match: (p) => p.startsWith("/agents") },
  { label: "Integrations", href: "/integrations", icon: Plug,         match: (p) => p.startsWith("/integrations") },
  { label: "Settings",     href: "/settings",     icon: SettingsIcon, match: (p) => p.startsWith("/settings") },
];

export default function MainSidebar() {
  const pathname = usePathname() || "/";

  return (
    <aside className="w-56 flex-shrink-0 bg-white border-r flex flex-col h-screen sticky top-0">
      {/* Logo */}
      <div className="px-4 py-4 border-b flex items-center gap-2.5">
        <div className="w-9 h-9 rounded-xl bg-indigo-600 flex items-center justify-center">
          <span className="text-white font-bold text-sm">AF</span>
        </div>
        <div className="min-w-0">
          <p className="text-sm font-bold text-slate-900 leading-none">AgentForge</p>
          <p className="text-[10px] text-slate-400 mt-0.5">AI App Builder</p>
        </div>
      </div>

      {/* Nav */}
      <nav className="flex-1 px-3 py-4 space-y-1">
        {NAV.map((item) => {
          const Icon = item.icon;
          const active = item.match(pathname);
          return (
            <Link
              key={item.href}
              href={item.href}
              className={cn(
                "flex items-center gap-2.5 px-3 py-2 rounded-lg text-sm font-medium transition-colors",
                active
                  ? "bg-indigo-50 text-indigo-700"
                  : "text-slate-600 hover:bg-slate-50 hover:text-slate-900"
              )}
            >
              <Icon className="h-4 w-4 flex-shrink-0" />
              {item.label}
            </Link>
          );
        })}
      </nav>

      {/* Footer */}
      <div className="px-4 py-3 border-t flex items-center justify-between text-[10px] text-slate-400">
        <span>{APP_VERSION}</span>
        <span className="font-mono">claude-sonnet-4-6</span>
      </div>
    </aside>
  );
}
