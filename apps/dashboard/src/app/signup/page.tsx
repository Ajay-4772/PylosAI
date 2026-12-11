"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { Button, Card, Input } from "@/components/ui";
import { authApi } from "@/lib/api";
import { saveSession } from "@/lib/auth";

export default function SignupPage() {
  const router = useRouter();
  const [gatewayUrl, setGatewayUrl] = useState("http://localhost:8000");
  const [orgName, setOrgName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const res = await authApi.signup(gatewayUrl, {
        org_name: orgName,
        email,
        password,
      });
      saveSession({
        gatewayUrl,
        apiKey: res.api_key,
        email: res.email,
        role: res.role,
        refreshToken: res.refresh_token,
      });
      router.replace("/dashboard");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create workspace.");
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
        <h1 className="mt-3 text-2xl font-bold text-[#111111]">Create your workspace</h1>
        <p className="mt-1 text-sm text-[#5a5247]">
          Registers an isolated organization with PostgreSQL Row-Level Security.
        </p>
        <form onSubmit={onSubmit} className="mt-6 space-y-4">
          <div>
            <label className="mb-1 block text-xs font-medium text-[#3f3932]">Gateway URL</label>
            <Input
              type="url"
              required
              value={gatewayUrl}
              onChange={(e) => setGatewayUrl(e.target.value)}
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-[#3f3932]">
              Organization Name
            </label>
            <Input
              required
              value={orgName}
              onChange={(e) => setOrgName(e.target.value)}
              placeholder="Acme AI"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-[#3f3932]">Work Email</label>
            <Input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@company.com"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-[#3f3932]">
              Password (min 8 chars)
            </label>
            <Input
              type="password"
              required
              minLength={8}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="••••••••"
            />
          </div>
          {error && <p className="text-sm text-[#991b1b]">{error}</p>}
          <Button type="submit" disabled={loading} className="w-full">
            {loading ? "Creating workspace..." : "Create Workspace"}
          </Button>
        </form>
        <p className="mt-4 text-center text-sm text-[#5a5247]">
          Already have an account?{" "}
          <Link href="/login" className="font-semibold text-[#111111] underline">
            Sign in
          </Link>
        </p>
      </Card>
    </div>
  );
}
