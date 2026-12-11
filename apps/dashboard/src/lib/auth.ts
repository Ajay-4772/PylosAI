"use client";

const STORAGE_KEY = "pylosai_dashboard_session";

export interface DashboardSession {
  gatewayUrl: string;
  apiKey: string;
}

export function loadSession(): DashboardSession | null {
  if (typeof window === "undefined") return null;
  const raw = window.sessionStorage.getItem(STORAGE_KEY);
  if (!raw) return null;
  try {
    const parsed = JSON.parse(raw) as Partial<DashboardSession>;
    if (!parsed.gatewayUrl || !parsed.apiKey) return null;
    return { gatewayUrl: parsed.gatewayUrl, apiKey: parsed.apiKey };
  } catch {
    return null;
  }
}

export function saveSession(session: DashboardSession): void {
  if (typeof window === "undefined") return;
  window.sessionStorage.setItem(
    STORAGE_KEY,
    JSON.stringify({
      gatewayUrl: session.gatewayUrl.replace(/\/+$/, ""),
      apiKey: session.apiKey.trim(),
    }),
  );
}

export function clearSession(): void {
  if (typeof window === "undefined") return;
  window.sessionStorage.removeItem(STORAGE_KEY);
}
