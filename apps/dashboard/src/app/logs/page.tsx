"use client";

import { useEffect, useState } from "react";
import { DashboardShell } from "@/components/shell";
import { Badge, Button, Card } from "@/components/ui";
import { adminApi, type RequestLogItem } from "@/lib/api";
import type { DashboardSession } from "@/lib/auth";

function LogsContent({ session }: { session: DashboardSession }) {
  const [logs, setLogs] = useState<RequestLogItem[]>([]);
  const [replayingId, setReplayingId] = useState<string | null>(null);
  const [replayOutput, setReplayOutput] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    adminApi
      .listLogs(session, 100)
      .then(setLogs)
      .catch((err: unknown) => setError(err instanceof Error ? err.message : "Failed to load logs"));
  }, [session]);

  async function handleReplay(logId: string) {
    setReplayingId(logId);
    setError(null);
    try {
      const res = await adminApi.replayLog(session, logId);
      setReplayOutput(JSON.stringify(res, null, 2));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Replay failed");
    } finally {
      setReplayingId(null);
    }
  }

  return (
    <div className="space-y-4">
      {error && <p className="text-sm text-red-600">{error}</p>}
      {replayOutput && (
        <Card className="border-blue-200 bg-blue-50">
          <div className="mb-2 flex items-center justify-between">
            <h2 className="text-sm font-semibold text-blue-900">Replay Response</h2>
            <Button variant="outline" onClick={() => setReplayOutput(null)}>
              Close
            </Button>
          </div>
          <pre className="max-h-60 overflow-auto rounded bg-white p-3 text-xs text-slate-800">
            {replayOutput}
          </pre>
        </Card>
      )}
      <Card>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b text-xs uppercase text-slate-500">
              <tr>
                <th className="py-2">Request ID</th>
                <th className="py-2">Model</th>
                <th className="py-2">Provider</th>
                <th className="py-2">Status</th>
                <th className="py-2">Latency</th>
                <th className="py-2">Error</th>
                <th className="py-2 text-right">Action</th>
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
                  <td className="py-2">{log.latency_ms.toFixed(1)} ms</td>
                  <td className="py-2 text-xs text-red-600">{log.error_message ?? "—"}</td>
                  <td className="py-2 text-right">
                    <Button
                      variant="outline"
                      disabled={replayingId === log.id}
                      onClick={() => handleReplay(log.id)}
                    >
                      {replayingId === log.id ? "Replaying..." : "Replay"}
                    </Button>
                  </td>
                </tr>
              ))}
              {logs.length === 0 && (
                <tr>
                  <td colSpan={7} className="py-6 text-center text-slate-400">
                    No request logs found.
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

export default function LogsPage() {
  return (
    <DashboardShell title="Request Logs & Replay">
      {(session) => <LogsContent session={session} />}
    </DashboardShell>
  );
}
