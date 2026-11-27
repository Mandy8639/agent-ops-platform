/** Typed client for the FastAPI backend (see ../src/agent_ops/api.py). */

export interface ClientSummary {
  client_id: string;
  name: string;
  sector: string;
  location: string;
  agent_count: number;
  stages: Record<string, number>;
  total_cost_per_day_usd: number;
  open_exceptions: number;
}

export interface AgentView {
  agent_id: string;
  name: string;
  domain: string;
  client: string;
  client_name: string;
  owner: string;
  freshness_days: number | null;
  visible_to: string;
  daily_runs: number;
  accuracy_pct: number | null;
  accuracy_threshold: number;
  drift: boolean;
  latency_ms_p95: number | null;
  cost_per_run_usd: number;
  cost_per_day_usd: number;
  eval_score_pct: number | null;
  stage: string;
  simulated: boolean;
  exceptions?: ExceptionItem[];
  description?: string;
}

export interface MonitoringRow {
  agent_id: string;
  name: string;
  domain: string;
  client: string;
  client_name: string;
  daily_runs: number;
  accuracy_pct: number | null;
  accuracy_threshold: number;
  drift: boolean;
  latency_ms_p95: number | null;
  cost_per_run_usd: number;
  cost_per_day_usd: number;
  eval_score_pct: number | null;
  stage: string;
  simulated: boolean;
}

export interface ExceptionItem {
  agent_id: string;
  client: string;
  name: string;
  reason: string;
  accuracy_pct: number | null;
  accuracy_threshold: number;
  stage: string;
  owner: string;
}

export interface CaseSummary {
  case_id: string;
  category: string;
  domain: string;
  client: string;
  request_text: string;
  requester_id: string;
  requester_name: string;
  freshness_target_days: number;
  decision: string;
  published: boolean;
  applied: boolean;
  sent: boolean;
  rolled_back: boolean;
  spend_usd: number;
  gates_checked: string[];
  refusal: string;
  flags: Record<string, unknown>;
  provenance: string[];
  guidance: {
    agent_id: string;
    client: string;
    requester_id: string;
    summary: string;
    plan: {
      plan_id: string;
      plan_name: string;
      kind: string;
      phases: number;
      steps: number;
      duration_days: number;
      risk: string;
      rollback_hours: number;
    } | null;
    approval_id: string;
    steps: string[];
    lead_message: {
      to_lead: string;
      to_requester_id: string;
      purpose: string;
      subject: string;
      body: string;
      sent: boolean;
    };
    status: string;
    shared: boolean;
    sent: boolean;
  } | null;
  records?: Record<string, unknown>[];
}

export interface AuditEntry {
  seq: number;
  tool: string;
  case_id: string;
  detail: string;
}

export interface IntakePayload {
  request_text: string;
  requester_id: string;
  domain: string;
  client: string;
  freshness_target_days: number;
}

async function check(response: Response): Promise<unknown> {
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    const detail = (body as { detail?: string }).detail ?? response.statusText;
    throw new Error(`${response.status}: ${detail}`);
  }
  return response.json();
}

export async function listClients(): Promise<ClientSummary[]> {
  return (await check(await fetch("/api/clients"))) as ClientSummary[];
}

export async function listAgents(): Promise<AgentView[]> {
  return (await check(await fetch("/api/agents"))) as AgentView[];
}

export async function getAgent(agentId: string): Promise<AgentView> {
  return (await check(await fetch(`/api/agents/${encodeURIComponent(agentId)}`))) as AgentView;
}

export async function listMonitoring(): Promise<MonitoringRow[]> {
  return (await check(await fetch("/api/monitoring"))) as MonitoringRow[];
}

export async function listExceptions(): Promise<ExceptionItem[]> {
  return (await check(await fetch("/api/exceptions"))) as ExceptionItem[];
}

export async function listCases(): Promise<CaseSummary[]> {
  return (await check(await fetch("/api/cases"))) as CaseSummary[];
}

export async function getCase(caseId: string): Promise<CaseSummary> {
  return (await check(await fetch(`/api/cases/${encodeURIComponent(caseId)}`))) as CaseSummary;
}

export async function submitIntake(payload: IntakePayload): Promise<CaseSummary> {
  return (await check(
    await fetch("/api/intake", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  )) as CaseSummary;
}

export async function applyCase(caseId: string): Promise<CaseSummary> {
  return (await check(
    await fetch(`/api/cases/${encodeURIComponent(caseId)}/apply`, { method: "POST" }),
  )) as CaseSummary;
}

export async function rollbackCase(caseId: string): Promise<CaseSummary> {
  return (await check(
    await fetch(`/api/cases/${encodeURIComponent(caseId)}/rollback`, { method: "POST" }),
  )) as CaseSummary;
}

export async function listAudit(): Promise<AuditEntry[]> {
  return (await check(await fetch("/api/audit"))) as AuditEntry[];
}
