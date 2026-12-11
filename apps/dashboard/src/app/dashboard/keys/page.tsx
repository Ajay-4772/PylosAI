"use client";

import { useEffect, useState, type FormEvent } from "react";
import { DashboardShell } from "@/components/shell";
import { Badge, Button, Card, Input } from "@/components/ui";
import { adminApi, type ApiKeySummary } from "@/lib/api";
import type { DashboardSession } from "@/lib/auth";

function KeysContent({ session }: { session: DashboardSession }) {
  const [keys, setKeys] = useState<ApiKeySummary[]>([]);
  const [name, setName] = useState("");
  const [issuedKey, setIssuedKey] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function refresh() {
    setKeys(await adminApi.listKeys(session));
  }

  useEffect(() => {
    refresh().catch((err: unknown) =>
      setError(err instanceof Error ? err.message : "Failed to load keys"),
    );
  }, [session]);

  async function handleCreate(e: FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      const created = await adminApi.createKey(session, name, ["chat:write", "models:read"]);
      setIssuedKey(created.api_key);
      setName("");
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create key");
    }
  }

  async function handleRevoke(id: string) {
    setError(null);
    try {
      await adminApi.revokeKey(session, id);
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to revoke key");
    }
  }

  return (
    <div className="space-y-6">
      <Card>
        <h2 className="mb-3 text-base font-semibold">Issue New API Key</h2>
        <form onSubmit={handleCreate} className="flex gap-3">
          <Input
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Key name (e.g. prod-backend)"
            required
          />
          <Button type="submit">Create Key</Button>
        </form>
        {issuedKey && (
          <div className="mt-3 rounded-lg border border-[#111111] bg-[#ede3d2] p-3 text-sm">
            <p className="font-semibold text-[#111111]">
              Copy this API key now — it will never be shown again:
            </p>
            <code className="mt-1 block break-all font-mono text-xs text-[#111111]">
              {issuedKey}
            </code>
          </div>
        )}
        {error && <p className="mt-2 text-sm text-[#991b1b]">{error}</p>}
      </Card>

      <Card>
        <table className="w-full text-left text-sm">
          <thead className="border-b border-[#d8ccb8] text-xs uppercase text-[#5a5247]">
            <tr>
              <th className="py-2">Name</th>
              <th className="py-2">Prefix</th>
              <th className="py-2">Scopes</th>
              <th className="py-2">Status</th>
              <th className="py-2 text-right">Action</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#d8ccb8]">
            {keys.map((k) => (
              <tr key={k.id}>
                <td className="py-2 font-medium">{k.name}</td>
                <td className="py-2 font-mono text-xs">{k.key_prefix}...</td>
                <td className="py-2 text-xs">{k.scopes.join(", ")}</td>
                <td className="py-2">
                  <Badge tone={k.revoked_at ? "danger" : "success"}>
                    {k.revoked_at ? "Revoked" : "Active"}
                  </Badge>
                </td>
                <td className="py-2 text-right">
                  {!k.revoked_at && (
                    <Button variant="danger" onClick={() => handleRevoke(k.id)}>
                      Revoke
                    </Button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </div>
  );
}

export default function KeysPage() {
  return (
    <DashboardShell title="API Keys">
      {(session) => <KeysContent session={session} />}
    </DashboardShell>
  );
}
