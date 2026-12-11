"use client";

import { useEffect, useState, type FormEvent } from "react";
import { DashboardShell } from "@/components/shell";
import { Badge, Button, Card, Input } from "@/components/ui";
import {
  adminApi,
  type ProviderCredentialItem,
  type ReadyStatus,
  type TeamItem,
} from "@/lib/api";
import type { DashboardSession } from "@/lib/auth";

function TeamsAndProvidersContent({ session }: { session: DashboardSession }) {
  const [teams, setTeams] = useState<TeamItem[]>([]);
  const [providers, setProviders] = useState<ProviderCredentialItem[]>([]);
  const [ready, setReady] = useState<ReadyStatus | null>(null);
  const [teamName, setTeamName] = useState("");
  const [providerName, setProviderName] = useState("openai");
  const [credLabel, setCredLabel] = useState("");
  const [credKey, setCredKey] = useState("");
  const [error, setError] = useState<string | null>(null);

  async function refresh() {
    const [t, p, r] = await Promise.all([
      adminApi.listTeams(session),
      adminApi.listProviders(session),
      adminApi.getReady(session),
    ]);
    setTeams(t);
    setProviders(p);
    setReady(r);
  }

  useEffect(() => {
    refresh().catch((err: unknown) =>
      setError(err instanceof Error ? err.message : "Failed to load"),
    );
  }, [session]);

  async function handleCreateTeam(e: FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      await adminApi.createTeam(session, teamName);
      setTeamName("");
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create team");
    }
  }

  async function handleAddProvider(e: FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      await adminApi.addProvider(session, {
        provider_name: providerName,
        label: credLabel,
        api_key: credKey,
      });
      setCredLabel("");
      setCredKey("");
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to add provider credential");
    }
  }

  return (
    <div className="space-y-6">
      {error && <p className="text-sm text-[#991b1b]">{error}</p>}

      <Card>
        <h2 className="mb-3 text-base font-semibold">Live Provider Health (/ready)</h2>
        <div className="flex flex-wrap gap-3">
          {ready &&
            Object.entries(ready.providers).map(([name, ok]) => (
              <Badge key={name} tone={ok ? "success" : "danger"}>
                {name}: {ok ? "Healthy" : "Down"}
              </Badge>
            ))}
        </div>
      </Card>

      <Card>
        <h2 className="mb-3 text-base font-semibold">Teams</h2>
        <form onSubmit={handleCreateTeam} className="mb-4 flex gap-3">
          <Input
            value={teamName}
            onChange={(e) => setTeamName(e.target.value)}
            placeholder="New team name"
            required
          />
          <Button type="submit">Create Team</Button>
        </form>
        <ul className="divide-y divide-[#d8ccb8] text-sm">
          {teams.map((t) => (
            <li key={t.id} className="flex justify-between py-2">
              <span className="font-medium">{t.name}</span>
              <span className="font-mono text-xs text-[#7c7265]">{t.id}</span>
            </li>
          ))}
        </ul>
      </Card>

      <Card>
        <h2 className="mb-3 text-base font-semibold">Encrypted Provider Credentials</h2>
        <form onSubmit={handleAddProvider} className="mb-4 grid grid-cols-1 gap-3 md:grid-cols-4">
          <select
            value={providerName}
            onChange={(e) => setProviderName(e.target.value)}
            className="rounded-lg border border-[#d8ccb8] bg-[#fcf9f4] px-3 py-2 text-sm text-[#111111]"
          >
            <option value="openai">openai</option>
            <option value="anthropic">anthropic</option>
            <option value="gemini">gemini</option>
            <option value="groq">groq</option>
            <option value="ollama">ollama</option>
            <option value="generic">generic</option>
          </select>
          <Input
            value={credLabel}
            onChange={(e) => setCredLabel(e.target.value)}
            placeholder="Label (e.g. prod-key)"
            required
          />
          <Input
            type="password"
            value={credKey}
            onChange={(e) => setCredKey(e.target.value)}
            placeholder="Upstream API key"
            required
          />
          <Button type="submit">Encrypt & Save</Button>
        </form>
        <ul className="divide-y divide-[#d8ccb8] text-sm">
          {providers.map((p) => (
            <li key={p.id} className="flex items-center justify-between py-2">
              <span>
                <strong>{p.provider_name}</strong> — {p.label}
              </span>
              <Badge tone={p.is_active ? "success" : "neutral"}>
                {p.is_active ? "Active" : "Inactive"}
              </Badge>
            </li>
          ))}
        </ul>
      </Card>
    </div>
  );
}

export default function TeamsPage() {
  return (
    <DashboardShell title="Teams & Providers">
      {(session) => <TeamsAndProvidersContent session={session} />}
    </DashboardShell>
  );
}
