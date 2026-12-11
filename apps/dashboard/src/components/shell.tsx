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
  { href: "/dashboard", label: "Overview", icon: LayoutDashboard },
  { href: "/dashboard/logs", label: "Request Logs", icon: Activity },
  { href: "/dashboard/usage", label: "Usage & Pricing", icon: BarChart3 },
  { href: "/dashboard/keys", label: "API Keys", icon: KeyRound },
  { href: "/dashboard/teams", label: "Teams & Providers", icon: Users },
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
      <div className="flex min-h-screen items-center justify-center bg-[#f6efe4] text-sm text-[#5a5247]">
        Loading PylosAI Control Plane...
      </div>
    );
  }

  return (
    <div className="flex min-h-screen bg-[#f6efe4] text-[#111111]">
      <aside className="flex w-64 flex-col border-r border-[#d8ccb8] bg-[#fcf9f4] p-5">
        <Link href="/" className="mb-6 block px-2">
          <span className="text-xl font-bold tracking-tight text-[#111111]">PylosAI</span>
          <p className="text-xs text-[#5a5247]">AI Gateway Control Plane</p>
        </Link>
        <nav className="flex-1 space-y-1">
          {NAV_ITEMS.map(({ href, label, icon: Icon }) => (
            <Link
              key={href}
              href={href}
              className={cn(
                "flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium transition",
                pathname === href
                  ? "bg-[#111111] text-[#fcf9f4]"
                  : "text-[#3f3932] hover:bg-[#ede3d2]",
              )}
            >
              <Icon className="h-4 w-4" />
              {label}
            </Link>
          ))}
        </nav>
        {session.email && (
          <div className="mb-2 border-t border-[#d8ccb8] px-2 pt-3 text-xs text-[#5a5247]">
            <p className="truncate font-medium text-[#111111]">{session.email}</p>
            <p className="uppercase tracking-wider">{session.role ?? "admin"}</p>
          </div>
        )}
        <button
          type="button"
          onClick={() => {
            clearSession();
            router.replace("/login");
          }}
          className="mt-2 flex items-center gap-2 rounded-lg px-3 py-2 text-sm font-medium text-[#3f3932] hover:bg-[#ede3d2]"
        >
          <LogOut className="h-4 w-4" />
          Sign out
        </button>
      </aside>
      <main className="flex-1 p-8">
        <h1 className="mb-6 text-2xl font-bold tracking-tight text-[#111111]">{title}</h1>
        {children(session)}
      </main>
    </div>
  );
}
