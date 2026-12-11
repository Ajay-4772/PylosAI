"use client";

import { useEffect, useState } from "react";
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { DashboardShell } from "@/components/shell";
import { Badge, Card } from "@/components/ui";
import { adminApi, type ReadyStatus, type RequestLogItem, type UsageRollupItem } from "@/lib/api";
import type { DashboardSession } from "@/lib/auth";

function OverviewContent({ session }: { session: DashboardSession }) {
  const [usage, setUsage] = useState<UsageRollupItem[]>([]);
  const [logs, setLogs] = useState<RequestLogItem[]>([]);
  const [ready, setReady] = useState<ReadyStatus | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([
      adminApi.getUsage(session, "model"),
      adminApi.listLogs(session, 5),
      adminApi.getReady(session),
    ])
      .then(([u, l, r]) => {
        setUsage(u);
        setLogs(l);
        setReady(r);
      })
      .catch((err: unknown) => setError(err instanceof Error ? err.message : "Failed to load"));
  }, [session]);

  const totalRequests = usage.reduce((acc, item) => acc + item.requests, 0);
  const totalTokens = usage.reduce((acc, item) => acc + item.total_tokens, 0);
  const totalCost = usage.reduce((acc, item) => acc + item.total_cost_usd, 0);
  const healthyCount = ready ? Object.values(ready.providers).filter(Boolean).length : 0;

  return (
    <div className="space-y-6">
      {error && <p className="text-sm text-red-600">{error}</p>}
      <div className="grid grid-cols-1 gap-4 md:grid-cols-4">
        <Card>
          <p className="text-xs font-medium text-slate-500">Total Requests</p>
          <p className="mt-1 text-2xl font-bold">{totalRequests.toLocaleString()}</p>
        </Card>
        <Card>
          <p className="text-xs font-medium text-slate-500">Total Spend</p>
          <p className="mt-1 text-2xl font-bold">${totalCost.toFixed(4)}</p>
        </Card>
        <Card>
          <p className="text-xs font-medium text-slate-500">Total Tokens</p>
          <p className="mt-1 text-2xl font-bold">{totalTokens.toLocaleString()}</p>
        </Card>
        <Card>
          <p className="text-xs font-medium text-slate-500">Healthy Providers</p>
          <p className="mt-1 text-2xl font-bold">
            {healthyCount} / {ready ? Object.keys(ready.providers).length : 0}
          </p>
        </Card>
      </div>

      <Card>
        <h2 className="mb-4 text-base font-semibold">Spend by Model (USD)</h2>
        <div className="h-64 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={usage}>
              <XAxis dataKey="group_key" fontSize={12} />
              <YAxis fontSize={12} />
              <Tooltip />
              <Bar dataKey="total_cost_usd" fill="#2563eb" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </Card>

      <Card>
        <h2 className="mb-3 text-base font-semibold">Recent Requests</h2>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b text-xs uppercase text-slate-500">
              <tr>
                <th className="py-2">Request ID</th>
                <th className="py-2">Model</th>
                <th className="py-2">Provider</th>
                <th className="py-2">Status</th>
                <th className="py-2">Cache</th>
                <th className="py-2">Latency</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {logs.map((log) => (
                <tr key={log.id}>
                  <td className="py-2 font-mono text-xs">{log.request_id}</td>
                  <td className="py-2">{log.model}</td>
                  <td className="py-2">{log.provider_name}</td>
                  <td className="py-2">
                    <Badge tone={log.status_code < 400 ? "success" : "danger"}>
                      {log.status_code}
                    </Badge>
                  </td>
                  <td className="py-2">{log.cache_status}</td>
                  <td className="py-2">{log.latency_ms.toFixed(1)} ms</td>
                </tr>
              ))}
              {logs.length === 0 && (
                <tr>
                  <td colSpan={6} className="py-4 text-center text-slate-400">
                    No request logs recorded yet.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}

export default function HomePage() {
  return (
    <DashboardShell title="Overview">
      {(session) => <OverviewContent session={session} />}
    </DashboardShell>
  );
}
