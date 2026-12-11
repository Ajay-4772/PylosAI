"""Typer + Rich CLI for PylosAI Gateway (`pylosai`)."""

import os
import subprocess
import time
from pathlib import Path
from typing import Annotated

import httpx
import typer
from rich.console import Console
from rich.table import Table

app = typer.Typer(name="pylosai", help="PylosAI AI Gateway CLI", no_args_is_help=True)
keys_app = typer.Typer(help="Manage PylosAI API keys")
providers_app = typer.Typer(help="Manage upstream LLM providers")
models_app = typer.Typer(help="Inspect available models")
logs_app = typer.Typer(help="Inspect gateway request logs")

app.add_typer(keys_app, name="keys")
app.add_typer(providers_app, name="providers")
app.add_typer(models_app, name="models")
app.add_typer(logs_app, name="logs")

console = Console()


def _base_url(gateway_url: str | None) -> str:
    raw = gateway_url or os.getenv("PYLOSAI_GATEWAY_URL") or "http://localhost:8000"
    return raw.rstrip("/")


def _headers(api_key: str | None) -> dict[str, str]:
    token = api_key or os.getenv("PYLOSAI_API_KEY", "")
    return {"Authorization": f"Bearer {token}"} if token else {}


@app.command()
def init(
    env_file: Annotated[Path, typer.Option(help="Path to .env file to create")] = Path(".env"),
) -> None:
    """Create a starter .env configuration file if missing."""
    if env_file.exists():
        console.print(f"[yellow]{env_file} already exists; skipping.[/yellow]")
        return
    env_file.write_text(
        "PYLOSAI_ENV=development\n"
        "PYLOSAI_PORT=8000\n"
        "PYLOSAI_SECRET_KEY=change-me-in-production\n"
        "PYLOSAI_OLLAMA_BASE_URL=http://localhost:11434\n",
        encoding="utf-8",
    )
    console.print(f"[green]Created {env_file}[/green]")


@app.command()
def start(
    host: str = "0.0.0.0",
    port: int = 8000,
    reload: bool = False,
) -> None:
    """Start the PylosAI Gateway server via uvicorn."""
    cmd = ["uvicorn", "pylosai.main:app", "--host", host, "--port", str(port)]
    if reload:
        cmd.append("--reload")
    console.print(f"[cyan]Starting PylosAI Gateway on {host}:{port}...[/cyan]")
    subprocess.run(cmd, check=True)


@app.command()
def status(gateway_url: str | None = None) -> None:
    """Check gateway /health and /ready provider status."""
    base = _base_url(gateway_url)
    with httpx.Client(timeout=5.0) as client:
        health = client.get(f"{base}/health").json()
        ready = client.get(f"{base}/ready").json()

    table = Table(title=f"PylosAI Status ({health.get('status', 'unknown')})")
    table.add_column("Provider")
    table.add_column("Healthy")
    for name, ok in ready.get("providers", {}).items():
        table.add_row(name, "[green]yes[/green]" if ok else "[red]no[/red]")
    console.print(table)


@keys_app.command("create")
def keys_create(
    name: str,
    gateway_url: str | None = None,
    api_key: str | None = None,
) -> None:
    """Issue a new PylosAI API key."""
    base = _base_url(gateway_url)
    with httpx.Client(timeout=10.0) as client:
        res = client.post(
            f"{base}/admin/keys",
            headers=_headers(api_key),
            json={"name": name, "scopes": ["chat:write", "models:read"]},
        )
        res.raise_for_status()
        data = res.json()
    console.print(f"[green]Created key '{data['name']}':[/green] {data['api_key']}")


@keys_app.command("list")
def keys_list(gateway_url: str | None = None, api_key: str | None = None) -> None:
    """List API keys."""
    base = _base_url(gateway_url)
    with httpx.Client(timeout=10.0) as client:
        res = client.get(f"{base}/admin/keys", headers=_headers(api_key))
        res.raise_for_status()
        rows = res.json()
    table = Table(title="API Keys")
    table.add_column("ID")
    table.add_column("Name")
    table.add_column("Prefix")
    table.add_column("Revoked")
    for row in rows:
        table.add_row(row["id"], row["name"], row["key_prefix"], str(bool(row["revoked_at"])))
    console.print(table)


@keys_app.command("revoke")
def keys_revoke(key_id: str, gateway_url: str | None = None, api_key: str | None = None) -> None:
    """Revoke an API key by ID."""
    base = _base_url(gateway_url)
    with httpx.Client(timeout=10.0) as client:
        res = client.delete(f"{base}/admin/keys/{key_id}", headers=_headers(api_key))
        res.raise_for_status()
    console.print(f"[green]Revoked key {key_id}[/green]")


@providers_app.command("add")
def providers_add(
    provider_name: str,
    label: str,
    provider_api_key: str,
    gateway_url: str | None = None,
    api_key: str | None = None,
) -> None:
    """Add an encrypted upstream provider credential."""
    base = _base_url(gateway_url)
    with httpx.Client(timeout=10.0) as client:
        res = client.post(
            f"{base}/admin/providers",
            headers=_headers(api_key),
            json={
                "provider_name": provider_name,
                "label": label,
                "api_key": provider_api_key,
            },
        )
        res.raise_for_status()
        data = res.json()
    console.print(f"[green]Saved credential {data['id']} ({data['provider_name']})[/green]")


@models_app.command("list")
def models_list(gateway_url: str | None = None) -> None:
    """List models exposed by /v1/models."""
    base = _base_url(gateway_url)
    with httpx.Client(timeout=10.0) as client:
        res = client.get(f"{base}/v1/models")
        res.raise_for_status()
        models = res.json().get("data", [])
    table = Table(title="Available Models")
    table.add_column("Model ID")
    table.add_column("Owned By")
    for m in models:
        table.add_row(m["id"], m["owned_by"])
    console.print(table)


@app.command()
def usage(
    group_by: str = "model",
    gateway_url: str | None = None,
    api_key: str | None = None,
) -> None:
    """Show aggregated usage and USD cost."""
    base = _base_url(gateway_url)
    with httpx.Client(timeout=10.0) as client:
        res = client.get(
            f"{base}/admin/usage",
            params={"group_by": group_by},
            headers=_headers(api_key),
        )
        res.raise_for_status()
        rows = res.json()
    table = Table(title=f"Usage (by {group_by})")
    table.add_column("Group")
    table.add_column("Requests")
    table.add_column("Tokens")
    table.add_column("Cost (USD)")
    for r in rows:
        table.add_row(
            r["group_key"],
            str(r["requests"]),
            str(r["total_tokens"]),
            f"${r['total_cost_usd']:.6f}",
        )
    console.print(table)


@logs_app.command("tail")
def logs_tail(
    limit: int = 20,
    gateway_url: str | None = None,
    api_key: str | None = None,
) -> None:
    """Display recent gateway request logs."""
    base = _base_url(gateway_url)
    with httpx.Client(timeout=10.0) as client:
        res = client.get(
            f"{base}/admin/logs",
            params={"limit": limit},
            headers=_headers(api_key),
        )
        res.raise_for_status()
        rows = res.json()
    table = Table(title="Recent Request Logs")
    table.add_column("Request ID")
    table.add_column("Model")
    table.add_column("Status")
    table.add_column("Latency (ms)")
    for r in rows:
        table.add_row(r["request_id"], r["model"], str(r["status_code"]), f"{r['latency_ms']:.1f}")
    console.print(table)


@app.command()
def bench(
    requests: int = 10,
    gateway_url: str | None = None,
) -> None:
    """Run a quick latency benchmark against /health."""
    base = _base_url(gateway_url)
    latencies: list[float] = []
    with httpx.Client(timeout=5.0) as client:
        for _ in range(requests):
            t0 = time.perf_counter()
            client.get(f"{base}/health").raise_for_status()
            latencies.append((time.perf_counter() - t0) * 1000.0)
    avg_ms = sum(latencies) / max(1, len(latencies))
    console.print(f"[green]Completed {requests} requests — avg {avg_ms:.2f} ms[/green]")
