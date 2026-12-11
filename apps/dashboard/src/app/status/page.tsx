"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Badge, Card } from "@/components/ui";

interface ReadyPayload {
  status: string;
  providers: Record<string, boolean>;
}

export default function StatusPage() {
  const [gatewayUrl] = useState("http://localhost:8000");
  const [ready, setReady] = useState<ReadyPayload | null>(null);
  const [offline, setOffline] = useState(false);

  useEffect(() => {
    fetch(`${gatewayUrl}/ready`)
      .then((r) => r.json() as Promise<ReadyPayload>)
      .then(setReady)
      .catch(() => setOffline(true));
  }, [gatewayUrl]);

  return (
    <div className="min-h-screen bg-[#f6efe4] px-6 py-16 text-[#111111]">
      <div className="mx-auto max-w-2xl space-y-6">
        <Link href="/" className="text-xs font-semibold uppercase tracking-wider text-[#5a5247]">
          ← Back to PylosAI
        </Link>
        <h1 className="text-3xl font-bold tracking-tight">System Status</h1>
        <Card>
          <div className="flex items-center justify-between">
            <span className="font-semibold">Gateway API</span>
            <Badge tone={offline ? "danger" : "success"}>
              {offline ? "Unreachable" : (ready?.status ?? "Checking...")}
            </Badge>
          </div>
        </Card>
        {ready && (
          <Card className="space-y-3">
            <h2 className="text-sm font-semibold uppercase tracking-wider text-[#5a5247]">
              Upstream Providers
            </h2>
            {Object.entries(ready.providers).map(([name, ok]) => (
              <div
                key={name}
                className="flex items-center justify-between border-t border-[#d8ccb8] pt-3"
              >
                <span className="capitalize">{name}</span>
                <Badge tone={ok ? "success" : "danger"}>{ok ? "Operational" : "Degraded"}</Badge>
              </div>
            ))}
          </Card>
        )}
      </div>
    </div>
  );
}
