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
      {error && <p className="text-sm text-[#991b1b]">{error}</p>}
      {replayOutput && (
        <Card className="border-[#111111] bg-[#ede3d2]">
          <div className="mb-2 flex items-center justify-between">
            <h2 className="text-sm font-semibold">Replay Response</h2>
            <Button variant="outline" onClick={() => setReplayOutput(null)}>
              Close
            </Button>
          </div>
          <pre className="max-h-60 overflow-auto rounded bg-[#fcf9f4] p-3 text-xs text-[#111111]">
            {replayOutput}
          </pre>
        </Card>
      )}
      <Card>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-[#d8ccb8] text-xs uppercase text-[#5a5247]">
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
            <tbody className="divide-y divide-[#d8ccb8]">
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
                  <td className="py-2 text-xs text-[#991b1b]">{log.error_message ?? "—"}</td>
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
                  <td colSpan={7} className="py-6 text-center text-[#7c7265]">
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
