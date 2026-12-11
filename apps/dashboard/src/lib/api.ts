import type { DashboardSession } from "@/lib/auth";

export interface ReadyStatus {
  status: string;
  providers: Record<string, boolean>;
}

export interface TeamItem {
  id: string;
  org_id: string;
  name: string;
}

export interface ApiKeySummary {
  id: string;
  name: string;
  key_prefix: string;
  scopes: string[];
  expires_at: string | null;
  revoked_at: string | null;
}

export interface CreateKeyResponse {
  id: string;
  name: string;
  key_prefix: string;
  api_key: string;
  scopes: string[];
}

export interface ProviderCredentialItem {
  id: string;
  provider_name: string;
  label: string;
  is_active: boolean;
}

export interface UsageRollupItem {
  group_key: string;
  requests: number;
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
  total_cost_usd: number;
}

export interface PricingItem {
  id: string;
  provider_name: string;
  model: string;
  input_per_1m_usd: number;
  output_per_1m_usd: number;
}

export interface RequestLogItem {
  id: string;
  request_id: string;
  model: string;
  provider_name: string;
  status_code: number;
  latency_ms: number;
  cache_status: string;
  error_message: string | null;
  created_at: string;
}

export interface AuthSessionResponse {
  org_id: string;
  user_id: string;
  email: string;
  role: string;
  api_key: string;
  refresh_token: string;
  expires_at: string;
}

export class ApiClientError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

async function requestJson<T>(
  session: DashboardSession,
  path: string,
  init: RequestInit = {},
): Promise<T> {
  const res = await fetch(`${session.gatewayUrl}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${session.apiKey}`,
      ...(init.headers ?? {}),
    },
  });
  if (!res.ok) {
    let message = `HTTP ${res.status}`;
    try {
      const body = (await res.json()) as { error?: { message?: string } };
      if (body.error?.message) message = body.error.message;
    } catch {
      // keep fallback HTTP message
    }
    throw new ApiClientError(message, res.status);
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

export const authApi = {
  signup: async (
    gatewayUrl: string,
    payload: { org_name: string; email: string; password: string },
  ): Promise<AuthSessionResponse> => {
    const res = await fetch(`${gatewayUrl.replace(/\/+$/, "")}/auth/signup`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      const body = (await res.json().catch(() => ({}))) as { error?: { message?: string } };
      throw new ApiClientError(body.error?.message ?? `HTTP ${res.status}`, res.status);
    }
    return (await res.json()) as AuthSessionResponse;
  },
  login: async (
    gatewayUrl: string,
    payload: { email: string; password: string },
  ): Promise<AuthSessionResponse> => {
    const res = await fetch(`${gatewayUrl.replace(/\/+$/, "")}/auth/login`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      const body = (await res.json().catch(() => ({}))) as { error?: { message?: string } };
      throw new ApiClientError(body.error?.message ?? `HTTP ${res.status}`, res.status);
    }
    return (await res.json()) as AuthSessionResponse;
  },
};

export const adminApi = {
  getReady: (s: DashboardSession) => requestJson<ReadyStatus>(s, "/ready"),
  listTeams: (s: DashboardSession) => requestJson<TeamItem[]>(s, "/admin/teams"),
  createTeam: (s: DashboardSession, name: string) =>
    requestJson<TeamItem>(s, "/admin/teams", {
      method: "POST",
      body: JSON.stringify({ name }),
    }),
  listKeys: (s: DashboardSession) => requestJson<ApiKeySummary[]>(s, "/admin/keys"),
  createKey: (s: DashboardSession, name: string, scopes: string[]) =>
    requestJson<CreateKeyResponse>(s, "/admin/keys", {
      method: "POST",
      body: JSON.stringify({ name, scopes }),
    }),
  revokeKey: (s: DashboardSession, id: string) =>
    requestJson<void>(s, `/admin/keys/${id}`, { method: "DELETE" }),
  listProviders: (s: DashboardSession) =>
    requestJson<ProviderCredentialItem[]>(s, "/admin/providers"),
  addProvider: (
    s: DashboardSession,
    payload: { provider_name: string; label: string; api_key: string },
  ) =>
    requestJson<ProviderCredentialItem>(s, "/admin/providers", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getUsage: (
    s: DashboardSession,
    groupBy: "day" | "key" | "team" | "model" | "provider" = "model",
  ) => requestJson<UsageRollupItem[]>(s, `/admin/usage?group_by=${groupBy}`),
  listPricing: (s: DashboardSession) => requestJson<PricingItem[]>(s, "/admin/pricing"),
  upsertPricing: (
    s: DashboardSession,
    payload: {
      provider_name: string;
      model: string;
      input_per_1m_usd: number;
      output_per_1m_usd: number;
    },
  ) =>
    requestJson<PricingItem>(s, "/admin/pricing", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  listLogs: (s: DashboardSession, limit = 50) =>
    requestJson<RequestLogItem[]>(s, `/admin/logs?limit=${limit}`),
  replayLog: (s: DashboardSession, logId: string) =>
    requestJson<Record<string, unknown>>(s, `/admin/logs/${logId}/replay`, {
      method: "POST",
    }),
};
