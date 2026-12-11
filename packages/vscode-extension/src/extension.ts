import * as vscode from "vscode";

interface UsageItem {
  total_cost_usd: number;
  requests: number;
}

export function activate(context: vscode.ExtensionContext): void {
  const statusBar = vscode.window.createStatusBarItem(vscode.StatusBarAlignment.Right, 100);
  statusBar.command = "pylosai.refreshStatus";
  statusBar.text = "$(pulse) PylosAI: connecting...";
  statusBar.show();

  async function refresh(): Promise<void> {
    const cfg = vscode.workspace.getConfiguration("pylosai");
    const baseUrl = String(cfg.get("gatewayUrl", "http://localhost:8000")).replace(/\/+$/, "");
    const apiKey = String(cfg.get("apiKey", "")).trim();

    try {
      const healthRes = await fetch(`${baseUrl}/health`);
      if (!healthRes.ok) {
        statusBar.text = "$(warning) PylosAI: unhealthy";
        return;
      }

      if (!apiKey) {
        statusBar.text = "$(check) PylosAI: online";
        statusBar.tooltip = "Set pylosai.apiKey to view live spend";
        return;
      }

      const usageRes = await fetch(`${baseUrl}/admin/usage?group_by=model`, {
        headers: { Authorization: `Bearer ${apiKey}` },
      });
      if (!usageRes.ok) {
        statusBar.text = "$(check) PylosAI: online";
        return;
      }
      const rows = (await usageRes.json()) as UsageItem[];
      const totalCost = rows.reduce((acc, r) => acc + r.total_cost_usd, 0);
      const totalReqs = rows.reduce((acc, r) => acc + r.requests, 0);
      statusBar.text = `$(check) PylosAI: $${totalCost.toFixed(4)} (${totalReqs} reqs)`;
      statusBar.tooltip = `Gateway: ${baseUrl}`;
    } catch {
      statusBar.text = "$(circle-slash) PylosAI: offline";
    }
  }

  context.subscriptions.push(
    statusBar,
    vscode.commands.registerCommand("pylosai.refreshStatus", refresh),
  );
  void refresh();
}

export function deactivate(): void {}
