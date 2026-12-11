"use client";

import { useEffect, useState, type FormEvent } from "react";
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { DashboardShell } from "@/components/shell";
import { Button, Card, Input } from "@/components/ui";
import { adminApi, type PricingItem, type UsageRollupItem } from "@/lib/api";
import type { DashboardSession } from "@/lib/auth";

type GroupBy = "model" | "provider" | "day" | "team" | "key";

function UsageContent({ session }: { session: DashboardSession }) {
  const [groupBy, setGroupBy] = useState<GroupBy>("model");
  const [usage, setUsage] = useState<UsageRollupItem[]>([]);
  const [pricing, setPricing] = useState<PricingItem[]>([]);
  const [providerName, setProviderName] = useState("openai");
  const [model, setModel] = useState("");
  const [inputRate, setInputRate] = useState("0");
  const [outputRate, setOutputRate] = useState("0");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    adminApi.getUsage(session, groupBy).then(setUsage).catch(() => {});
  }, [session, groupBy]);

  useEffect(() => {
    adminApi.listPricing(session).then(setPricing).catch(() => {});
  }, [session]);

  async function handleSavePricing(e: FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      await adminApi.upsertPricing(session, {
        provider_name: providerName,
        model,
        input_per_1m_usd: Number(inputRate),
        output_per_1m_usd: Number(outputRate),
      });
      setModel("");
      setPricing(await adminApi.listPricing(session));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save pricing");
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap gap-2">
        {(["model", "provider", "day", "team", "key"] as const).map((tab) => (
          <Button
            key={tab}
            variant={groupBy === tab ? "primary" : "outline"}
            onClick={() => setGroupBy(tab)}
          >
            By {tab}
          </Button>
        ))}
      </div>

      <Card>
        <h2 className="mb-4 text-base font-semibold">Cost & Token Rollup ({groupBy})</h2>
        <div className="h-64 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={usage}>
              <XAxis dataKey="group_key" fontSize={12} stroke="#5a5247" />
              <YAxis fontSize={12} stroke="#5a5247" />
              <Tooltip />
              <Bar dataKey="total_cost_usd" fill="#111111" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </Card>

      <Card>
        <h2 className="mb-3 text-base font-semibold">Model Pricing (USD per 1M tokens)</h2>
        <form onSubmit={handleSavePricing} className="mb-4 grid grid-cols-1 gap-3 md:grid-cols-5">
          <Input
            value={providerName}
            onChange={(e) => setProviderName(e.target.value)}
            placeholder="Provider (openai)"
            required
          />
          <Input
            value={model}
            onChange={(e) => setModel(e.target.value)}
            placeholder="Model (gpt-4o)"
            required
          />
          <Input
            type="number"
            step="0.0001"
            min="0"
            value={inputRate}
            onChange={(e) => setInputRate(e.target.value)}
            placeholder="Input $/1M"
            required
          />
          <Input
            type="number"
            step="0.0001"
            min="0"
            value={outputRate}
            onChange={(e) => setOutputRate(e.target.value)}
            placeholder="Output $/1M"
            required
          />
          <Button type="submit">Save Pricing</Button>
        </form>
        {error && <p className="mb-2 text-sm text-[#991b1b]">{error}</p>}
        <table className="w-full text-left text-sm">
          <thead className="border-b border-[#d8ccb8] text-xs uppercase text-[#5a5247]">
            <tr>
              <th className="py-2">Provider</th>
              <th className="py-2">Model</th>
              <th className="py-2">Input $/1M</th>
              <th className="py-2">Output $/1M</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#d8ccb8]">
            {pricing.map((p) => (
              <tr key={p.id}>
                <td className="py-2">{p.provider_name}</td>
                <td className="py-2 font-mono text-xs">{p.model}</td>
                <td className="py-2">${p.input_per_1m_usd}</td>
                <td className="py-2">${p.output_per_1m_usd}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </div>
  );
}

export default function UsagePage() {
  return (
    <DashboardShell title="Usage & Pricing">
      {(session) => <UsageContent session={session} />}
    </DashboardShell>
  );
}
