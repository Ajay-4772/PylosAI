import Link from "next/link";
import { Activity, ArrowRight, Cpu, DollarSign, Lock, ShieldCheck, Zap } from "lucide-react";

const FEATURES = [
  {
    icon: Zap,
    title: "One-Line Drop-In",
    desc: "Change base_url in any OpenAI SDK. Route across OpenAI, Anthropic, Gemini, Groq, Ollama, and vLLM.",
  },
  {
    icon: Activity,
    title: "Circuit Breakers & Fallback",
    desc: "Per-provider circuit breakers, exponential backoff with jitter, weighted load balancing, and pre-stream SSE fallback.",
  },
  {
    icon: Cpu,
    title: "Two-Tier Caching",
    desc: "Sub-millisecond Redis exact-match cache paired with pgvector semantic similarity caching and false-hit guards.",
  },
  {
    icon: Lock,
    title: "Zero-Trust Multi-Tenancy",
    desc: "PostgreSQL FORCE ROW LEVEL SECURITY, SHA-256 API keys, AES-256-GCM provider secrets, and immutable audit logs.",
  },
  {
    icon: ShieldCheck,
    title: "PII & Injection Guardrails",
    desc: "Reversible PII masking (email, phone, card, Aadhaar, PAN), prompt-injection heuristics, and custom plugin hooks.",
  },
  {
    icon: DollarSign,
    title: "Budgets & Observability",
    desc: "Redis Lua RPM/TPM token buckets, monthly spend caps, non-blocking async logs, OpenTelemetry, and Prometheus /metrics.",
  },
];

export default function LandingPage() {
  return (
    <div className="min-h-screen bg-[#f6efe4] text-[#111111]">
      <header className="border-b border-[#d8ccb8] bg-[#fcf9f4]/90 backdrop-blur">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-6 py-4">
          <Link href="/" className="text-xl font-bold tracking-tight">
            PylosAI
          </Link>
          <nav className="hidden items-center gap-6 text-sm font-medium text-[#3f3932] md:flex">
            <a href="#features" className="hover:text-[#111111]">
              Features
            </a>
            <a href="#architecture" className="hover:text-[#111111]">
              Architecture
            </a>
            <Link href="/status" className="hover:text-[#111111]">
              Status
            </Link>
            <Link href="/dashboard" className="hover:text-[#111111]">
              Control Plane
            </Link>
          </nav>
          <div className="flex items-center gap-3">
            <Link
              href="/login"
              className="rounded-lg border border-[#111111] px-4 py-2 text-sm font-medium hover:bg-[#ede3d2]"
            >
              Sign in
            </Link>
            <Link
              href="/signup"
              className="rounded-lg bg-[#111111] px-4 py-2 text-sm font-medium text-[#fcf9f4] hover:bg-[#2a2a2a]"
            >
              Get Started
            </Link>
          </div>
        </div>
      </header>

      <section className="mx-auto grid max-w-6xl gap-12 px-6 py-20 md:grid-cols-2 md:items-center">
        <div>
          <span className="inline-block rounded-full border border-[#d8ccb8] bg-[#fcf9f4] px-3 py-1 text-xs font-semibold uppercase tracking-wider text-[#5a5247]">
            Open-Source AI Gateway · MIT License
          </span>
          <h1 className="mt-5 text-4xl font-bold leading-tight tracking-tight md:text-5xl">
            One gateway between your apps and every LLM provider.
          </h1>
          <p className="mt-5 text-lg leading-relaxed text-[#4a433b]">
            Adopt PylosAI with a single line change. Get automatic provider fallback, Redis +
            pgvector caching, PII guardrails, Lua rate limits, monthly budgets, and real-time cost
            observability.
          </p>
          <div className="mt-8 flex flex-wrap gap-4">
            <Link
              href="/signup"
              className="inline-flex items-center gap-2 rounded-lg bg-[#111111] px-6 py-3 text-sm font-semibold text-[#fcf9f4] hover:bg-[#2a2a2a]"
            >
              Create Free Workspace <ArrowRight className="h-4 w-4" />
            </Link>
            <Link
              href="/login"
              className="inline-flex items-center rounded-lg border border-[#111111] px-6 py-3 text-sm font-semibold hover:bg-[#ede3d2]"
            >
              Open Dashboard
            </Link>
          </div>
        </div>

        <div className="rounded-2xl border border-[#111111] bg-[#111111] p-6 text-[#fcf9f4] shadow-lg">
          <div className="mb-3 flex items-center justify-between border-b border-[#2e2a24] pb-3 text-xs text-[#c7bba8]">
            <span>1-Line Integration</span>
            <span>OpenAI-Compatible</span>
          </div>
          <pre className="overflow-x-auto font-mono text-xs leading-6 text-[#f6efe4]">
            {`from openai import OpenAI

client = OpenAI(
    base_url="http://localhost:8000/v1",
    api_key="pyl_live_...",
)

res = client.chat.completions.create(
    model="smart",  # routes gpt-4.1 -> claude -> gemini
    messages=[{"role": "user", "content": "Hello!"}],
)`}
          </pre>
          <div className="mt-4 grid grid-cols-3 gap-3 border-t border-[#2e2a24] pt-4 text-center">
            <div>
              <p className="text-lg font-bold">7.2 ms</p>
              <p className="text-[11px] text-[#c7bba8]">Median Overhead</p>
            </div>
            <div>
              <p className="text-lg font-bold">6</p>
              <p className="text-[11px] text-[#c7bba8]">LLM Adapters</p>
            </div>
            <div>
              <p className="text-lg font-bold">100%</p>
              <p className="text-[11px] text-[#c7bba8]">RLS Tenant Isolation</p>
            </div>
          </div>
        </div>
      </section>

      <section id="features" className="border-t border-[#d8ccb8] bg-[#fcf9f4] py-20">
        <div className="mx-auto max-w-6xl px-6">
          <h2 className="text-3xl font-bold tracking-tight">Built for Production Reliability</h2>
          <p className="mt-2 text-[#5a5247]">
            Every layer engineered to eliminate single points of failure and runaway AI spend.
          </p>
          <div className="mt-10 grid gap-6 md:grid-cols-3">
            {FEATURES.map(({ icon: Icon, title, desc }) => (
              <div
                key={title}
                className="rounded-xl border border-[#d8ccb8] bg-[#f6efe4] p-6"
              >
                <div className="mb-4 inline-flex rounded-lg bg-[#111111] p-2.5 text-[#fcf9f4]">
                  <Icon className="h-5 w-5" />
                </div>
                <h3 className="text-lg font-semibold">{title}</h3>
                <p className="mt-2 text-sm leading-relaxed text-[#4a433b]">{desc}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      <section id="architecture" className="mx-auto max-w-6xl px-6 py-16">
        <div className="rounded-2xl border border-[#d8ccb8] bg-[#fcf9f4] p-8">
          <h2 className="text-2xl font-bold tracking-tight">9-Step Request Pipeline</h2>
          <p className="mt-2 text-sm text-[#5a5247]">
            Sub-10ms critical path. Logging and billing rollups run asynchronously and never block
            your response.
          </p>
          <div className="mt-6 grid gap-3 text-xs font-medium md:grid-cols-3">
            {[
              "1. Request ID (X-Request-ID)",
              "2. Auth & Postgres RLS Context",
              "3. Redis Lua RPM/TPM & Budgets",
              "4. Input PII Mask & Guardrails",
              "5. Redis Exact & pgvector Cache",
              "6. Router, Retries & Circuit Breaker",
              "7. Multi-Provider Adapter & SSE",
              "8. Output Unmask & Decimal Cost",
              "9. Async Queue Logs & Prometheus",
            ].map((step) => (
              <div
                key={step}
                className="rounded-lg border border-[#d8ccb8] bg-[#f6efe4] px-4 py-3 text-[#111111]"
              >
                {step}
              </div>
            ))}
          </div>
        </div>
      </section>

      <footer className="border-t border-[#d8ccb8] bg-[#fcf9f4] py-8 text-sm text-[#5a5247]">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-6">
          <span>© 2026 PylosAI · MIT License</span>
          <div className="flex gap-6">
            <Link href="/status" className="hover:text-[#111111]">
              System Status
            </Link>
            <Link href="/login" className="hover:text-[#111111]">
              Sign In
            </Link>
            <Link href="/signup" className="hover:text-[#111111]">
              Sign Up
            </Link>
          </div>
        </div>
      </footer>
    </div>
  );
}
