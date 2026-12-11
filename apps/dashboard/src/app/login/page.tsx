"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { Button, Card, Input } from "@/components/ui";
import { adminApi, authApi } from "@/lib/api";
import { saveSession } from "@/lib/auth";

export default function LoginPage() {
  const router = useRouter();
  const [mode, setMode] = useState<"password" | "apikey">("password");
  const [gatewayUrl, setGatewayUrl] = useState("http://localhost:8000");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [apiKey, setApiKey] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      if (mode === "password") {
        const res = await authApi.login(gatewayUrl, { email, password });
        saveSession({
          gatewayUrl,
          apiKey: res.api_key,
          email: res.email,
          role: res.role,
          refreshToken: res.refresh_token,
        });
      } else {
        const session = { gatewayUrl: gatewayUrl.replace(/\/+$/, ""), apiKey: apiKey.trim() };
        await adminApi.listTeams(session);
        saveSession(session);
      }
      router.replace("/dashboard");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to authenticate with gateway.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-[#f6efe4] p-4">
      <Card className="w-full max-w-md">
        <Link href="/" className="text-xs font-semibold uppercase tracking-wider text-[#5a5247]">
          ← Back to PylosAI
        </Link>
        <h1 className="mt-3 text-2xl font-bold text-[#111111]">Sign in to PylosAI</h1>
        <div className="mt-4 grid grid-cols-2 gap-2 rounded-lg bg-[#ede3d2] p-1">
          <button
            type="button"
            onClick={() => setMode("password")}
            className={`rounded-md py-1.5 text-xs font-semibold transition ${
              mode === "password" ? "bg-[#111111] text-[#fcf9f4]" : "text-[#3f3932]"
            }`}
          >
            Email & Password
          </button>
          <button
            type="button"
            onClick={() => setMode("apikey")}
            className={`rounded-md py-1.5 text-xs font-semibold transition ${
              mode === "apikey" ? "bg-[#111111] text-[#fcf9f4]" : "text-[#3f3932]"
            }`}
          >
            API Key
          </button>
        </div>
        <form onSubmit={onSubmit} className="mt-5 space-y-4">
          <div>
            <label className="mb-1 block text-xs font-medium text-[#3f3932]">Gateway URL</label>
            <Input
              type="url"
              required
              value={gatewayUrl}
              onChange={(e) => setGatewayUrl(e.target.value)}
            />
          </div>
          {mode === "password" ? (
            <>
              <div>
                <label className="mb-1 block text-xs font-medium text-[#3f3932]">Email</label>
                <Input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="you@company.com"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-[#3f3932]">Password</label>
                <Input
                  type="password"
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="••••••••"
                />
              </div>
            </>
          ) : (
            <div>
              <label className="mb-1 block text-xs font-medium text-[#3f3932]">API Key</label>
              <Input
                type="password"
                required
                value={apiKey}
                onChange={(e) => setApiKey(e.target.value)}
                placeholder="pyl_live_..."
              />
            </div>
          )}
          {error && <p className="text-sm text-[#991b1b]">{error}</p>}
          <Button type="submit" disabled={loading} className="w-full">
            {loading ? "Signing in..." : "Sign in"}
          </Button>
        </form>
        <p className="mt-4 text-center text-sm text-[#5a5247]">
          New to PylosAI?{" "}
          <Link href="/signup" className="font-semibold text-[#111111] underline">
            Create workspace
          </Link>
        </p>
      </Card>
    </div>
  );
}
