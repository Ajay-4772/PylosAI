"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";
import {
  Activity,
  BarChart3,
  KeyRound,
  LayoutDashboard,
  LogOut,
  Users,
} from "lucide-react";
import { clearSession, loadSession, type DashboardSession } from "@/lib/auth";
import { cn } from "@/components/ui";

const NAV_ITEMS = [
  { href: "/", label: "Overview", icon: LayoutDashboard },
  { href: "/logs", label: "Request Logs", icon: Activity },
  { href: "/usage", label: "Usage & Pricing", icon: BarChart3 },
  { href: "/keys", label: "API Keys", icon: KeyRound },
  { href: "/teams", label: "Teams & Providers", icon: Users },
];

export function DashboardShell({
  title,
  children,
}: {
  title: string;
  children: (session: DashboardSession) => ReactNode;
}) {
  const pathname = usePathname();
  const router = useRouter();
  const [session, setSession] = useState<DashboardSession | null>(null);
  const [checked, setChecked] = useState(false);

  useEffect(() => {
    const active = loadSession();
    if (!active) {
      router.replace("/login");
    } else {
      setSession(active);
    }
    setChecked(true);
  }, [router]);

  if (!checked || !session) {
    return (
      <div className="flex min-h-screen items-center justify-center text-sm text-slate-500">
        Loading PylosAI Dashboard...
      </div>
    );
  }

  return (
    <div className="flex min-h-screen bg-slate-50">
      <aside className="flex w-60 flex-col border-r border-slate-200 bg-white p-4">
        <div className="mb-6 px-2">
          <span className="text-lg font-bold tracking-tight text-slate-900">PylosAI</span>
          <p className="text-xs text-slate-500">AI Gateway Control Plane</p>
        </div>
        <nav className="flex-1 space-y-1">
          {NAV_ITEMS.map(({ href, label, icon: Icon }) => (
            <Link
              key={href}
              href={href}
              className={cn(
                "flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium transition",
                pathname === href
                  ? "bg-blue-50 text-blue-700"
                  : "text-slate-600 hover:bg-slate-100 hover:text-slate-900",
              )}
            >
              <Icon className="h-4 w-4" />
              {label}
            </Link>
          ))}
        </nav>
        <button
          type="button"
          onClick={() => {
            clearSession();
            router.replace("/login");
          }}
          className="mt-4 flex items-center gap-2 rounded-lg px-3 py-2 text-sm font-medium text-slate-600 hover:bg-slate-100"
        >
          <LogOut className="h-4 w-4" />
          Sign out
        </button>
      </aside>
      <main className="flex-1 p-8">
        <h1 className="mb-6 text-2xl font-semibold text-slate-900">{title}</h1>
        {children(session)}
      </main>
    </div>
  );
}
