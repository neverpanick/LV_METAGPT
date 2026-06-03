"use client";
import { ReactNode, useEffect, useState } from "react";
import Link from "next/link";
import { Plus, Wifi, WifiOff } from "lucide-react";
import { Button } from "@/components/ui/button";
import MainSidebar from "./MainSidebar";

interface Props {
  title: string;
  subtitle?: string;
  children: ReactNode;
  rightSlot?: ReactNode;
  showNewProject?: boolean;
}

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export default function AppShell({ title, subtitle, children, rightSlot, showNewProject = true }: Props) {
  const [apiOk, setApiOk] = useState<boolean | null>(null);

  useEffect(() => {
    let cancelled = false;
    const check = async () => {
      try {
        const res = await fetch(`${API_BASE}/health`, { cache: "no-store" });
        if (!cancelled) setApiOk(res.ok);
      } catch {
        if (!cancelled) setApiOk(false);
      }
    };
    check();
    const id = setInterval(check, 15000);
    return () => {
      cancelled = true;
      clearInterval(id);
    };
  }, []);

  return (
    <div className="flex min-h-screen bg-slate-50">
      <MainSidebar />
      <div className="flex-1 flex flex-col min-w-0">
        <header className="bg-white border-b sticky top-0 z-10">
          <div className="px-6 py-3 flex items-center gap-4">
            <div className="flex-1 min-w-0">
              <h1 className="text-base font-semibold text-slate-900 leading-tight truncate">{title}</h1>
              {subtitle && <p className="text-xs text-slate-500 truncate">{subtitle}</p>}
            </div>
            <div className="flex items-center gap-3 flex-shrink-0">
              <span className="flex items-center gap-1.5 text-xs text-slate-500">
                {apiOk ? (
                  <>
                    <Wifi className="h-3.5 w-3.5 text-green-500" />
                    <span className="hidden sm:inline">API connected</span>
                  </>
                ) : (
                  <>
                    <WifiOff className="h-3.5 w-3.5 text-red-400" />
                    <span className="hidden sm:inline">{apiOk === false ? "Disconnected" : "Checking…"}</span>
                  </>
                )}
              </span>
              {rightSlot}
              {showNewProject && (
                <Link href="/">
                  <Button size="sm" className="h-8 gap-1.5 bg-indigo-600 hover:bg-indigo-700 text-xs">
                    <Plus className="h-3.5 w-3.5" />
                    New Project
                  </Button>
                </Link>
              )}
            </div>
          </div>
        </header>
        <main className="flex-1 overflow-y-auto">{children}</main>
      </div>
    </div>
  );
}
