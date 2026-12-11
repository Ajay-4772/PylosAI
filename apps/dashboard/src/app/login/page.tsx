"use client";

import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { Button, Card, Input } from "@/components/ui";
import { adminApi } from "@/lib/api";
import { saveSession } from "@/lib/auth";

export default function LoginPage() {
  const router = useRouter();
  const [gatewayUrl, setGatewayUrl] = useState("http://localhost:8000");
  const [apiKey, setApiKey] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    const session = { gatewayUrl: gatewayUrl.replace(/\/+$/, ""), apiKey: apiKey.trim() };
    try {
      await adminApi.listTeams(session);
      saveSession(session);
      router.replace("/");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to authenticate with gateway.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-50 p-4">
      <Card className="w-full max-w-md">
        <h1 className="text-xl font-bold text-slate-900">Sign in to PylosAI</h1>
        <p className="mt-1 text-sm text-slate-500">
          Connect using your PylosAI Gateway URL and API key.
        </p>
        <form onSubmit={onSubmit} className="mt-6 space-y-4">
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700">Gateway URL</label>
            <Input
              type="url"
              required
              value={gatewayUrl}
              onChange={(e) => setGatewayUrl(e.target.value)}
              placeholder="http://localhost:8000"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700">API Key</label>
            <Input
              type="password"
              required
              value={apiKey}
              onChange={(e) => setApiKey(e.target.value)}
              placeholder="pyl_live_..."
            />
          </div>
          {error && <p className="text-sm text-red-600">{error}</p>}
          <Button type="submit" disabled={loading} className="w-full">
            {loading ? "Connecting..." : "Connect"}
          </Button>
        </form>
      </Card>
    </div>
  );
}
