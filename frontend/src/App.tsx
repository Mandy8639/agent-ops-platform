import { useCallback, useEffect, useState } from "react";
import {
  applyCase,
  getAgent,
  getAllam,
  getAtsExecution,
  getCase,
  getEngagement,
  getDeployments,
  getOrderToCare,
  getRevenueField,
  getFieldDeployment,
  getPromptWorkbench,
  getProtoSprint,
  getReferralIntake,
  getRlTasks,
  getSandbox,
  isSnapshotMode,
  listAgents,
  listAudit,
  listCases,
  listClients,
  listEngagements,
  listExceptions,
  listMonitoring,
  rollbackCase,
  submitIntake,
  type AgentView,
  type AllamReport,
  type AtsExecutionResponse,
  type AuditEntry,
  type DeploymentsResponse,
  type OrderToCareResponse,
  type RevenueFieldResponse,
  type FieldDeploymentResponse,
  type PromptWorkbenchResponse,
  type CaseSummary,
  type ClientSummary,
  type EngagementDetail,
  type EngagementSummary,
  type ExceptionItem,
  type MonitoringRow,
  type ProtoSprintResponse,
  type ReferralIntakeResponse,
  type RlTasksResponse,
  type SandboxResponse,
} from "./api";

type Tab =
  | "fleet"
  | "queue"
  | "monitoring"
  | "audit"
  | "engagements"
  | "allam"
  | "rl"
  | "sandbox"
  | "sprint"
  | "ats"
  | "referral"
  | "deployments"
  | "ordertocare"
  | "revenuefield"
  | "field"
  | "prompts";

function sar(amount: number): string {
  return `SAR ${amount.toLocaleString("en-US")}`;
}

const DECISION_CLASS: Record<string, string> = {
  PROPOSE: "badge propose",
  HOLD: "badge hold",
  PAUSE: "badge pause",
  BLOCK: "badge block",
  REFUSED: "badge refused",
};

function decisionBadge(decision: string): string {
  return DECISION_CLASS[decision] ?? "badge";
}

function flagList(flags: Record<string, unknown>): string[] {
  const out: string[] = [];
  for (const [key, value] of Object.entries(flags)) {
    if (Array.isArray(value) && value.length > 0) {
      out.push(`${key}: ${value.map((v) => String(v)).join("; ")}`);
    } else if (typeof value === "string" && value) {
      out.push(`${key}: ${value}`);
    }
  }
  return out;
}

export default function App() {
  const [tab, setTab] = useState<Tab>("fleet");
  const [clients, setClients] = useState<ClientSummary[]>([]);
  const [agents, setAgents] = useState<AgentView[]>([]);
  const [cases, setCases] = useState<CaseSummary[]>([]);
  const [monitoring, setMonitoring] = useState<MonitoringRow[]>([]);
  const [exceptions, setExceptions] = useState<ExceptionItem[]>([]);
  const [audit, setAudit] = useState<AuditEntry[]>([]);
  const [clientFilter, setClientFilter] = useState<string>("all");
  const [selectedAgent, setSelectedAgent] = useState<AgentView | null>(null);
  const [selectedCase, setSelectedCase] = useState<CaseSummary | null>(null);
  const [engagements, setEngagements] = useState<EngagementSummary[]>([]);
  const [selectedEngagement, setSelectedEngagement] = useState<EngagementDetail | null>(null);
  const [allam, setAllam] = useState<AllamReport | null>(null);
  const [rlTasks, setRlTasks] = useState<RlTasksResponse | null>(null);
  const [sandbox, setSandbox] = useState<SandboxResponse | null>(null);
  const [protoSprint, setProtoSprint] = useState<ProtoSprintResponse | null>(null);
  const [atsExecution, setAtsExecution] = useState<AtsExecutionResponse | null>(null);
  const [referralIntake, setReferralIntake] = useState<ReferralIntakeResponse | null>(null);
  const [deployments, setDeployments] = useState<DeploymentsResponse | null>(null);
  const [orderToCare, setOrderToCare] = useState<OrderToCareResponse | null>(null);
  const [revenueField, setRevenueField] = useState<RevenueFieldResponse | null>(null);
  const [fieldDeployment, setFieldDeployment] = useState<FieldDeploymentResponse | null>(null);
  const [promptWorkbench, setPromptWorkbench] = useState<PromptWorkbenchResponse | null>(null);
  const [error, setError] = useState<string>("");
  const [notice, setNotice] = useState<string>("");

  const [intakeText, setIntakeText] = useState("");
  const [intakeRequester, setIntakeRequester] = useState("REQ-01");
  const [intakeDomain, setIntakeDomain] = useState("leads");
  const [intakeClient, setIntakeClient] = useState("CL-01");
  const [intakeFreshness, setIntakeFreshness] = useState(7);

  const refresh = useCallback(async () => {
    try {
      const [c, a, cs, m, e, au, eng, al, rl, sb, ps, ax, ri, dp, oc, rf, fd, pw] =
        await Promise.all([
        listClients(),
        listAgents(),
        listCases(),
        listMonitoring(),
        listExceptions(),
        listAudit(),
        listEngagements(),
        getAllam(),
        getRlTasks(),
        getSandbox(),
        getProtoSprint(),
        getAtsExecution(),
        getReferralIntake(),
        getDeployments(),
        getOrderToCare(),
        getRevenueField(),
        getFieldDeployment(),
        getPromptWorkbench(),
      ]);
      setClients(c);
      setAgents(a);
      setCases(cs);
      setMonitoring(m);
      setExceptions(e);
      setAudit(au);
      setEngagements(eng);
      setAllam(al);
      setRlTasks(rl);
      setSandbox(sb);
      setProtoSprint(ps);
      setAtsExecution(ax);
      setReferralIntake(ri);
      setDeployments(dp);
      setOrderToCare(oc);
      setRevenueField(rf);
      setFieldDeployment(fd);
      setPromptWorkbench(pw);
      setError("");
      if (isSnapshotMode()) {
        setNotice(
          "Frozen snapshot: the live API is not connected in this demo, so the data below is the committed snapshot and actions are read-only.",
        );
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  async function openAgent(agentId: string) {
    try {
      setSelectedAgent(await getAgent(agentId));
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  async function openCase(caseId: string) {
    try {
      setSelectedCase(await getCase(caseId));
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  async function openEngagement(engagementId: string) {
    try {
      setSelectedEngagement(await getEngagement(engagementId));
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  async function onIntake(event: React.FormEvent) {
    event.preventDefault();
    setNotice("");
    try {
      const created = await submitIntake({
        request_text: intakeText,
        requester_id: intakeRequester,
        domain: intakeDomain,
        client: intakeClient,
        freshness_target_days: intakeFreshness,
      });
      setNotice(`Intake ${created.case_id} queued as ${created.decision}. Nothing was sent.`);
      setIntakeText("");
      await refresh();
      await openCase(created.case_id);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  async function onApply(caseId: string) {
    if (!window.confirm("Gate 2: confirm this production change and the client message?")) {
      return;
    }
    try {
      const updated = await applyCase(caseId);
      setNotice(`${caseId} applied and the client message was sent.`);
      await refresh();
      setSelectedCase(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  async function onRollback(caseId: string) {
    if (!window.confirm("Gate 2: confirm rolling back this applied change?")) {
      return;
    }
    try {
      const updated = await rollbackCase(caseId);
      setNotice(`${caseId} rolled back.`);
      await refresh();
      setSelectedCase(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  const visibleAgents = agents.filter((a) => clientFilter === "all" || a.client === clientFilter);
  const counts = {
    propose: cases.filter((c) => c.decision === "PROPOSE").length,
    hold: cases.filter((c) => c.decision === "HOLD").length,
    pause: cases.filter((c) => c.decision === "PAUSE").length,
    block: cases.filter((c) => c.decision === "BLOCK").length,
  };

  return (
    <div className="app">
      <header>
        <div>
          <h1>Agent Ops Platform</h1>
          <p className="subtitle">
            Multi-client agent deployment &amp; operations — onboard, eval, deploy, monitor, roll
            back. Synthetic demo data; production metrics are simulated.
          </p>
        </div>
        <div className="header-stats">
          <span>{agents.length} agents</span>
          <span>{clients.length} clients</span>
          <span>{exceptions.length} open exceptions</span>
          <span>
            queue: {counts.propose} propose · {counts.hold} hold · {counts.pause} pause ·{" "}
            {counts.block} block
          </span>
        </div>
      </header>

      {error && (
        <div className="alert error" role="alert">
          {error} <button onClick={() => setError("")}>Dismiss</button>
        </div>
      )}
      {notice && (
        <div className="alert ok" role="status">
          {notice} <button onClick={() => setNotice("")}>Dismiss</button>
        </div>
      )}

      <nav className="tabs">
        {(
          [
            ["fleet", "Fleet"],
            ["queue", "Deploy queue"],
            ["monitoring", "Monitoring"],
            ["audit", "Audit"],
            ["engagements", "Engagements"],
            ["allam", "ALLaM cell"],
            ["rl", "RL tasks"],
            ["sandbox", "Sandbox"],
            ["sprint", "Proto Sprint"],
            ["ats", "ATS Execution"],
            ["referral", "Referral Intake"],
            ["deployments", "Deployments"],
            ["ordertocare", "Order-to-Care"],
            ["revenuefield", "Revenue Field"],
            ["field", "Field Deployment"],
            ["prompts", "Prompt Workbench"],
          ] as [Tab, string][]
        ).map(([key, label]) => (
          <button
            key={key}
            className={tab === key ? "tab active" : "tab"}
            onClick={() => setTab(key)}
          >
            {label}
          </button>
        ))}
        <button className="tab refresh" onClick={refresh}>
          Refresh
        </button>
      </nav>

      {tab === "fleet" && (
        <section>
          <div className="cards">
            {clients.map((c) => (
              <div
                key={c.client_id}
                className="card"
                onClick={() => setClientFilter(c.client_id)}
                role="button"
              >
                <h3>{c.name}</h3>
                <p>
                  {c.sector} · {c.location}
                </p>
                <p>
                  {c.agent_count} agents · ${c.total_cost_per_day_usd.toFixed(2)}/day simulated
                </p>
                <p>
                  {c.open_exceptions} open exceptions · stages:{" "}
                  {Object.entries(c.stages)
                    .map(([stage, n]) => `${stage} ${n}`)
                    .join(", ")}
                </p>
              </div>
            ))}
          </div>

          <div className="toolbar">
            <label>
              Client{" "}
              <select value={clientFilter} onChange={(e) => setClientFilter(e.target.value)}>
                <option value="all">All clients</option>
                {clients.map((c) => (
                  <option key={c.client_id} value={c.client_id}>
                    {c.name}
                  </option>
                ))}
              </select>
            </label>
          </div>

          <table>
            <thead>
              <tr>
                <th>Agent</th>
                <th>Client</th>
                <th>Domain</th>
                <th>Stage</th>
                <th>Eval</th>
                <th>Accuracy</th>
                <th>p95 latency</th>
                <th>Cost/day*</th>
              </tr>
            </thead>
            <tbody>
              {visibleAgents.map((a) => (
                <tr
                  key={a.agent_id}
                  onClick={() => openAgent(a.agent_id)}
                  className={a.drift ? "drift" : ""}
                >
                  <td>
                    {a.name} <span className="muted">({a.agent_id})</span>
                  </td>
                  <td>{a.client_name}</td>
                  <td>{a.domain}</td>
                  <td>{a.stage}</td>
                  <td>{a.eval_score_pct ?? "—"}%</td>
                  <td>
                    {a.accuracy_pct ?? "—"}% / {a.accuracy_threshold}%
                    {a.drift && <span className="badge pause"> drift</span>}
                  </td>
                  <td>{a.latency_ms_p95 ?? "—"} ms</td>
                  <td>${a.cost_per_day_usd.toFixed(2)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="muted">* Simulated cost, derived from corpus facts. Not real production data.</p>

          {selectedAgent && (
            <div className="detail">
              <h2>
                {selectedAgent.name} ({selectedAgent.agent_id})
              </h2>
              <p>{selectedAgent.description}</p>
              <p>
                Client: {selectedAgent.client_name} · Domain: {selectedAgent.domain} · Stage:{" "}
                {selectedAgent.stage} · Owner: {selectedAgent.owner} · Freshness:{" "}
                {selectedAgent.freshness_days ?? "unknown"}d · Visible to:{" "}
                {selectedAgent.visible_to}
              </p>
              <p>
                Eval {selectedAgent.eval_score_pct ?? "—"}% · Accuracy{" "}
                {selectedAgent.accuracy_pct ?? "—"}% (threshold {selectedAgent.accuracy_threshold}
                %) · p95 {selectedAgent.latency_ms_p95 ?? "—"} ms · {selectedAgent.daily_runs}{" "}
                runs/day · ${selectedAgent.cost_per_run_usd.toFixed(2)}/run
              </p>
              <h3>Open exceptions</h3>
              {selectedAgent.exceptions && selectedAgent.exceptions.length > 0 ? (
                <ul>
                  {selectedAgent.exceptions.map((e, i) => (
                    <li key={i}>
                      {e.reason} (stage {e.stage})
                    </li>
                  ))}
                </ul>
              ) : (
                <p>None.</p>
              )}
              <button onClick={() => setSelectedAgent(null)}>Close</button>
            </div>
          )}
        </section>
      )}

      {tab === "queue" && (
        <section>
          <form className="intake" onSubmit={onIntake}>
            <h2>Intake — gate 1</h2>
            <p className="muted">
              Submit a one-sentence ops request. Gate 1 confirms the plan may be prepared and
              queued for the ops lead. Nothing is sent to the client from this form.
            </p>
            <label>
              Request
              <input
                value={intakeText}
                onChange={(e) => setIntakeText(e.target.value)}
                placeholder="Deploy Lead Qualifier for Harbor Financial Group."
                required
              />
            </label>
            <label>
              Requester
              <select value={intakeRequester} onChange={(e) => setIntakeRequester(e.target.value)}>
                <option value="REQ-01">Maya Lindqvist (Harbor ops lead)</option>
                <option value="REQ-02">Tom Alvarez (Deployment Strategist)</option>
                <option value="REQ-03">Sarah Kim (Cascade process owner)</option>
                <option value="REQ-04">James Osei (Northgate support lead)</option>
              </select>
            </label>
            <label>
              Domain
              <select value={intakeDomain} onChange={(e) => setIntakeDomain(e.target.value)}>
                <option value="leads">leads</option>
                <option value="intake">intake</option>
                <option value="support">support</option>
              </select>
            </label>
            <label>
              Client
              <select value={intakeClient} onChange={(e) => setIntakeClient(e.target.value)}>
                <option value="CL-01">Harbor Financial Group</option>
                <option value="CL-02">Cascade Care Network</option>
                <option value="CL-03">Northgate Retail Group</option>
              </select>
            </label>
            <label>
              Freshness target (days)
              <input
                type="number"
                min={1}
                value={intakeFreshness}
                onChange={(e) => setIntakeFreshness(Number(e.target.value))}
              />
            </label>
            <button type="submit">Submit intake (gate 1)</button>
          </form>

          <table>
            <thead>
              <tr>
                <th>Case</th>
                <th>Category</th>
                <th>Client</th>
                <th>Domain</th>
                <th>Decision</th>
                <th>State</th>
                <th>Request</th>
              </tr>
            </thead>
            <tbody>
              {cases.map((c) => (
                <tr key={c.case_id} onClick={() => openCase(c.case_id)}>
                  <td>{c.case_id}</td>
                  <td>{c.category}</td>
                  <td>{c.client}</td>
                  <td>{c.domain}</td>
                  <td>
                    <span className={decisionBadge(c.decision)}>{c.decision}</span>
                  </td>
                  <td>
                    {c.rolled_back
                      ? "rolled back"
                      : c.applied
                        ? "applied"
                        : c.published
                          ? "drafted"
                          : "—"}
                  </td>
                  <td className="request">{c.request_text}</td>
                </tr>
              ))}
            </tbody>
          </table>

          {selectedCase && (
            <div className="detail">
              <h2>
                {selectedCase.case_id} — {selectedCase.decision}
              </h2>
              <p>{selectedCase.request_text}</p>
              <p>
                Requester: {selectedCase.requester_name} ({selectedCase.requester_id}) · Client:{" "}
                {selectedCase.client} · Domain: {selectedCase.domain} · Freshness target:{" "}
                {selectedCase.freshness_target_days}d · Spend: ${selectedCase.spend_usd.toFixed(2)}
              </p>
              <p>
                Gates checked: {selectedCase.gates_checked.join(", ") || "—"}
                {selectedCase.refusal && ` · Refusal: ${selectedCase.refusal}`}
              </p>
              {flagList(selectedCase.flags).length > 0 && (
                <>
                  <h3>Flags</h3>
                  <ul>
                    {flagList(selectedCase.flags).map((f, i) => (
                      <li key={i}>{f}</li>
                    ))}
                  </ul>
                </>
              )}
              {selectedCase.guidance && (
                <>
                  <h3>Ops draft — {selectedCase.guidance.agent_id} (draft only)</h3>
                  <p>{selectedCase.guidance.summary}</p>
                  {selectedCase.guidance.plan && (
                    <p>
                      Plan {selectedCase.guidance.plan.plan_id}:{" "}
                      {selectedCase.guidance.plan.plan_name} —{" "}
                      {selectedCase.guidance.plan.phases} phases,{" "}
                      {selectedCase.guidance.plan.steps} steps,{" "}
                      {selectedCase.guidance.plan.duration_days} days,{" "}
                      {selectedCase.guidance.plan.risk} risk, rollback in{" "}
                      {selectedCase.guidance.plan.rollback_hours}h. Approval:{" "}
                      {selectedCase.guidance.approval_id}.
                    </p>
                  )}
                  <ol>
                    {selectedCase.guidance.steps.map((s, i) => (
                      <li key={i}>{s}</li>
                    ))}
                  </ol>
                  <h3>Lead message (draft, not sent)</h3>
                  <p>
                    <strong>To:</strong> {selectedCase.guidance.lead_message.to_lead}
                  </p>
                  <p>
                    <strong>Subject:</strong> {selectedCase.guidance.lead_message.subject}
                  </p>
                  <p>{selectedCase.guidance.lead_message.body}</p>
                </>
              )}
              <div className="actions">
                {selectedCase.decision === "PROPOSE" && !selectedCase.applied && (
                  <button onClick={() => onApply(selectedCase.case_id)}>
                    Apply — gate 2 confirmation
                  </button>
                )}
                {selectedCase.applied && !selectedCase.rolled_back && (
                  <button onClick={() => onRollback(selectedCase.case_id)}>
                    Roll back — gate 2 confirmation
                  </button>
                )}
                <button onClick={() => setSelectedCase(null)}>Close</button>
              </div>
            </div>
          )}
        </section>
      )}

      {tab === "monitoring" && (
        <section>
          <h2>Exception queue ({exceptions.length} open)</h2>
          {exceptions.length === 0 ? (
            <p>No open exceptions.</p>
          ) : (
            <table>
              <thead>
                <tr>
                  <th>Agent</th>
                  <th>Reason</th>
                  <th>Accuracy</th>
                  <th>Stage</th>
                  <th>Owner</th>
                </tr>
              </thead>
              <tbody>
                {exceptions.map((e, i) => (
                  <tr key={i}>
                    <td>
                      {e.name} <span className="muted">({e.agent_id})</span>
                    </td>
                    <td>{e.reason}</td>
                    <td>
                      {e.accuracy_pct ?? "—"}% / {e.accuracy_threshold}%
                    </td>
                    <td>{e.stage}</td>
                    <td>{e.owner}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}

          <h2>Production metrics (simulated)</h2>
          <p className="muted">
            Deterministic derivations of corpus facts — traffic, latency, cost, accuracy. Not real
            production evidence.
          </p>
          <table>
            <thead>
              <tr>
                <th>Agent</th>
                <th>Client</th>
                <th>Stage</th>
                <th>Runs/day</th>
                <th>Accuracy</th>
                <th>p95 latency</th>
                <th>Cost/day</th>
                <th>Eval</th>
              </tr>
            </thead>
            <tbody>
              {monitoring.map((m) => (
                <tr key={m.agent_id} className={m.drift ? "drift" : ""}>
                  <td>
                    {m.name} <span className="muted">({m.agent_id})</span>
                  </td>
                  <td>{m.client_name}</td>
                  <td>{m.stage}</td>
                  <td>{m.daily_runs}</td>
                  <td>
                    {m.accuracy_pct ?? "—"}% / {m.accuracy_threshold}%
                    {m.drift && <span className="badge pause"> drift</span>}
                  </td>
                  <td>{m.latency_ms_p95 ?? "—"} ms</td>
                  <td>${m.cost_per_day_usd.toFixed(2)}</td>
                  <td>{m.eval_score_pct ?? "—"}%</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}

      {tab === "audit" && (
        <section>
          <h2>Audit trail</h2>
          <p className="muted">Every tool call, in order. Nothing is published without a gate.</p>
          <table>
            <thead>
              <tr>
                <th>#</th>
                <th>Tool</th>
                <th>Case</th>
                <th>Detail</th>
              </tr>
            </thead>
            <tbody>
              {audit.map((e) => (
                <tr key={e.seq}>
                  <td>{e.seq}</td>
                  <td>{e.tool}</td>
                  <td>{e.case_id}</td>
                  <td>{e.detail}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}
      {tab === "engagements" && (
        <section>
          <h2>HUMAIN Shift engagement layer</h2>
          <p className="muted">
            The forward-deployed commercial lifecycle as working software: AE-partnered scoping
            intake, a proof-of-value gate on a frozen eval (a scoped use case cannot advance to
            delivery unless its eval clears the bar, and a held engagement stays held), and a
            milestone + billing ledger where billing exists only against completed milestones
            and retries never duplicate. All customers and figures are synthetic — this models
            the lifecycle; it is not HUMAIN employment or real revenue.
          </p>
          <table>
            <thead>
              <tr>
                <th>Engagement</th>
                <th>Customer</th>
                <th>Sector</th>
                <th>Stage</th>
                <th>PoV gate</th>
                <th>Milestones</th>
                <th>Billed / contract</th>
              </tr>
            </thead>
            <tbody>
              {engagements.map((e) => (
                <tr key={e.engagement_id} onClick={() => openEngagement(e.engagement_id)}>
                  <td>{e.engagement_id}</td>
                  <td>{e.customer}</td>
                  <td>{e.sector}</td>
                  <td>{e.stage}</td>
                  <td>
                    {e.pov_status === "passed" && (
                      <span className="badge propose">PoV passed {e.pov_score_pct}%</span>
                    )}
                    {e.pov_status === "held" && <span className="badge hold">PoV held</span>}
                    {e.pov_status === "not_run" && <span className="badge">not run</span>}
                  </td>
                  <td>
                    {e.milestones_completed}/{e.milestones_total}
                  </td>
                  <td>
                    {sar(e.billed_sar)} / {sar(e.contract_value_sar)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>

          {selectedEngagement && (
            <div className="detail">
              <h2>
                {selectedEngagement.engagement_id} — {selectedEngagement.customer}
              </h2>
              <p>
                <strong>Need:</strong> {selectedEngagement.intake.customer_need}
              </p>
              <p>
                <strong>Use case:</strong> {selectedEngagement.intake.use_case}
              </p>
              <p>
                AE partner: {selectedEngagement.intake.ae_partner} · Data sources:{" "}
                {selectedEngagement.intake.data_sources.join(", ")}
              </p>
              <h3>Success criteria (frozen at scoping)</h3>
              <ul>
                {selectedEngagement.intake.success_criteria.map((c, i) => (
                  <li key={i}>{c}</li>
                ))}
              </ul>
              <h3>Proof-of-value gate</h3>
              {selectedEngagement.pov ? (
                <>
                  <p>
                    {selectedEngagement.pov.passed}/{selectedEngagement.pov.total} probes passed
                    ({selectedEngagement.pov.score_pct}%) · status {selectedEngagement.pov.status}
                    {selectedEngagement.pov.critical_failures.length > 0 &&
                      ` · critical failures: ${selectedEngagement.pov.critical_failures.join(", ")}`}
                  </p>
                  <ul>
                    {selectedEngagement.pov.results.map((r) => (
                      <li key={r.probe_id}>
                        {r.probe_id} ({r.kind}): {r.passed ? "pass" : "FAIL"} — {r.detail}
                      </li>
                    ))}
                  </ul>
                </>
              ) : (
                <p>Not run yet — the engagement is still at scoping.</p>
              )}
              <h3>Milestones &amp; billing ledger</h3>
              <table>
                <thead>
                  <tr>
                    <th>Milestone</th>
                    <th>Amount</th>
                    <th>Status</th>
                  </tr>
                </thead>
                <tbody>
                  {selectedEngagement.milestones.map((m) => (
                    <tr key={m.milestone_id}>
                      <td>
                        {m.milestone_id} — {m.title}
                      </td>
                      <td>{sar(m.amount_sar)}</td>
                      <td>{m.status}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {selectedEngagement.billing_events.length > 0 ? (
                <ul>
                  {selectedEngagement.billing_events.map((b) => (
                    <li key={b.event_id}>
                      #{b.seq} {b.event_id}: {sar(b.amount_sar)} against {b.milestone_id} (key{" "}
                      {b.idempotency_key}) — {b.note}
                    </li>
                  ))}
                </ul>
              ) : (
                <p>No billing events — billing exists only against completed milestones.</p>
              )}
              <button onClick={() => setSelectedEngagement(null)}>Close</button>
            </div>
          )}
        </section>
      )}

      {tab === "allam" && (
        <section>
          <h2>ALLaM model cell</h2>
          <p className="muted">
            HUMAIN's open-weights model (ALLaM-7B-Instruct-preview, Apache-2.0) served with vLLM
            and graded on a frozen 32-case bilingual slice — English and Arabic groundedness,
            abstention, and answer format, all checked deterministically. The claim is narrow:
            the model was served and evaluated with the house eval discipline. It is not a
            benchmark result and not a claim of Arabic fluency.
          </p>
          {allam && allam.status === "complete" ? (
            <>
              <p>
                <strong>
                  {allam.passed}/{allam.total} passed ({((allam.pass_rate ?? 0) * 100).toFixed(1)}
                  %)
                </strong>{" "}
                · model {allam.model} · temperature 0, seed 42
              </p>
              <p>
                By category:{" "}
                {Object.entries(allam.by_category ?? {})
                  .map(([k, v]) => `${k} ${v.passed}/${v.total}`)
                  .join(" · ")}{" "}
                — by language:{" "}
                {Object.entries(allam.by_lang ?? {})
                  .map(([k, v]) => `${k} ${v.passed}/${v.total}`)
                  .join(" · ")}
              </p>
              <table>
                <thead>
                  <tr>
                    <th>Case</th>
                    <th>Lang</th>
                    <th>Category</th>
                    <th>Result</th>
                    <th>Model answer</th>
                  </tr>
                </thead>
                <tbody>
                  {(allam.results ?? []).map((r) => (
                    <tr key={r.case_id}>
                      <td>{r.case_id}</td>
                      <td>{r.lang}</td>
                      <td>{r.category}</td>
                      <td>
                        {r.passed ? (
                          <span className="badge propose">pass</span>
                        ) : (
                          <span className="badge block">fail</span>
                        )}
                      </td>
                      <td className="request">{r.completion}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </>
          ) : (
            <p>The cell has not been run in this checkout yet (eval_allam/report.json is absent).</p>
          )}
        </section>
      )}

      {tab === "rl" && (
        <section>
          <h2>Synthetic RL-task pipeline</h2>
          <p className="muted">
            Seeded task generation plus a deterministic grader/reward harness — the task-and-eval
            half of RL post-training work. Three task families (ledger reconciliation, grid
            navigation, string transforms) are generated by applying seeded valid actions, so
            every task is solvable by construction and its generating sequence is the reference
            trajectory. The grader replays a candidate trajectory and pays reward 1.0 only for an
            exact, fully valid solve; partial progress earns distance-based partial credit, and
            an invalid action stops the replay and halves the reward. Same task + same
            trajectory always yields the same reward. This pipeline does not train a policy — RL
            training itself is out of scope here.
          </p>
          {rlTasks && rlTasks.report.status === "complete" ? (
            <>
              <p>
                <strong>
                  Frozen eval: {rlTasks.report.correct}/{rlTasks.report.total} cases pass
                </strong>{" "}
                —{" "}
                {Object.entries(rlTasks.report.by_category ?? {})
                  .map(([k, v]) => `${k} ${v.correct}/${v.total}`)
                  .join(" · ")}
              </p>
              <h3>Sample generated tasks (seed 7, difficulty 2)</h3>
              <table>
                <thead>
                  <tr>
                    <th>Task</th>
                    <th>Family</th>
                    <th>Prompt</th>
                    <th>Initial state</th>
                    <th>Goal state</th>
                    <th>Reference</th>
                  </tr>
                </thead>
                <tbody>
                  {rlTasks.samples.map((s) => (
                    <tr key={s.task_id}>
                      <td>{s.task_id}</td>
                      <td>{s.family}</td>
                      <td className="request">{s.prompt}</td>
                      <td className="request">{JSON.stringify(s.initial_state)}</td>
                      <td className="request">{JSON.stringify(s.goal_state)}</td>
                      <td>
                        {s.reference_steps} steps · reward {s.reference_reward.toFixed(2)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </>
          ) : (
            <p>The frozen RL-task eval has not been run in this checkout yet.</p>
          )}
        </section>
      )}

      {tab === "sandbox" && (
        <section>
          <h2>Sandbox execution service</h2>
          <p className="muted">
            Submitted code runs in an isolated child process with a scrubbed environment: a
            wall-clock timeout kills the process group, OS resource limits cap CPU seconds,
            memory and file size, and guards block subprocess execution, network access,
            os.system/exec and ctypes loading. Clean runs pass through unaffected. Honest scope:
            this is a local subprocess sandbox — no VM/microVM isolation and no network
            namespace — and the frozen eval claims only the enforcements below.
          </p>
          {sandbox && sandbox.report.status === "complete" ? (
            <>
              <p>
                <strong>
                  Frozen eval: {sandbox.report.correct}/{sandbox.report.total} cases pass
                </strong>{" "}
                —{" "}
                {Object.entries(sandbox.report.by_category ?? {})
                  .map(([k, v]) => `${k} ${v.correct}/${v.total}`)
                  .join(" · ")}{" "}
                · default limits: {sandbox.default_limits.timeout_s}s timeout ·{" "}
                {sandbox.default_limits.cpu_s}s CPU · {sandbox.default_limits.memory_mb} MB
                memory · {sandbox.default_limits.file_mb} MB files
              </p>
              <h3>What is enforced</h3>
              <ul>
                {sandbox.enforcements.map((e, i) => (
                  <li key={i}>{e}</li>
                ))}
              </ul>
              <h3>Frozen cases</h3>
              <table>
                <thead>
                  <tr>
                    <th>Case</th>
                    <th>Category</th>
                    <th>Outcome</th>
                    <th>Result</th>
                  </tr>
                </thead>
                <tbody>
                  {(sandbox.report.results ?? []).map((r) => (
                    <tr key={r.case_id}>
                      <td>{r.case_id}</td>
                      <td>{r.category}</td>
                      <td>{r.detail?.status ?? "—"}</td>
                      <td>
                        {r.ok ? (
                          <span className="badge propose">as expected</span>
                        ) : (
                          <span className="badge block">MISMATCH</span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </>
          ) : (
            <p>The frozen sandbox eval has not been run in this checkout yet.</p>
          )}
        </section>
      )}

      {tab === "sprint" && (
        <section>
          <h2>Proto Sprint — proof of value in a timebox</h2>
          <p className="muted">
            A rapid prototyping track on the platform's spine: a customer brief with a written,
            measurable success bar agreed before anything is built; a frozen eval authored on
            day one of the sprint (locked as the record's second artefact, before the build);
            a working vertical slice — retrieval, governed answers with citations, a memo tool
            behind the human gate — scored against the bar at a proof-of-value gate. The same
            brief is also scoped as a platform engagement, so the platform's own PoV gate
            decides advancement. Everything here is synthetic demo data.
          </p>
          {protoSprint ? (
            <>
              <p>
                <strong>
                  {protoSprint.sprint.brief.client_name} — {protoSprint.sprint.brief.industry}
                </strong>{" "}
                · sponsor: {protoSprint.sprint.brief.sponsor} · timebox:{" "}
                {protoSprint.sprint.brief.timebox_days} working days · gate verdict:{" "}
                <span
                  className={
                    protoSprint.sprint.gate.verdict === "PASS"
                      ? "badge propose"
                      : protoSprint.sprint.gate.verdict === "CONDITIONAL"
                        ? "badge hold"
                        : "badge block"
                  }
                >
                  {protoSprint.sprint.gate.verdict}
                </span>{" "}
                · frozen eval {protoSprint.sprint.eval.passed}/{protoSprint.sprint.eval.total}{" "}
                cases · platform engagement {protoSprint.sprint.engagement.engagement_id}:{" "}
                {protoSprint.sprint.engagement.advance_decision}
                {protoSprint.suite_report
                  ? ` · sprint-machinery suite ${protoSprint.suite_report.correct}/${protoSprint.suite_report.total} cases`
                  : ""}
              </p>
              <h3>The brief</h3>
              <p>{protoSprint.sprint.brief.problem_statement}</p>
              <h3>The written success bar vs what was measured</h3>
              <table>
                <thead>
                  <tr>
                    <th>Criterion</th>
                    <th>Bar</th>
                    <th>Measured</th>
                    <th>Critical</th>
                    <th>Met</th>
                  </tr>
                </thead>
                <tbody>
                  {protoSprint.sprint.gate.criteria.map((c) => (
                    <tr key={c.metric_key}>
                      <td>{c.name}</td>
                      <td>{Math.round(c.threshold * 100)}%</td>
                      <td>
                        {c.passed}/{c.total} ({Math.round(c.measured * 100)}%)
                      </td>
                      <td>{c.critical ? "yes" : "no"}</td>
                      <td>
                        {c.met ? (
                          <span className="badge propose">met</span>
                        ) : (
                          <span className="badge block">missed</span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <h3>Frozen eval cases (spec locked at intake)</h3>
              <p className="muted">spec sha256: {protoSprint.sprint.eval.spec_sha256}</p>
              <table>
                <thead>
                  <tr>
                    <th>Case</th>
                    <th>Kind</th>
                    <th>Detail</th>
                    <th>Result</th>
                  </tr>
                </thead>
                <tbody>
                  {protoSprint.sprint.eval.results.map((r) => (
                    <tr key={r.case_id}>
                      <td>{r.case_id}</td>
                      <td>{r.kind}</td>
                      <td>{r.detail}</td>
                      <td>
                        {r.ok ? (
                          <span className="badge propose">as expected</span>
                        ) : (
                          <span className="badge block">MISMATCH</span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <h3>Sprint record — phases and scope cuts</h3>
              <table>
                <thead>
                  <tr>
                    <th>#</th>
                    <th>Phase</th>
                    <th>Artefact</th>
                    <th>Detail</th>
                  </tr>
                </thead>
                <tbody>
                  {protoSprint.sprint.artefacts.map((a) => (
                    <tr key={a.seq}>
                      <td>{a.seq}</td>
                      <td>{a.phase}</td>
                      <td>{a.kind}</td>
                      <td>{a.detail}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <ul>
                {protoSprint.sprint.brief.scope_cut.map((cut) => (
                  <li key={cut.item}>
                    <strong>Cut:</strong> {cut.item} — {cut.reason}
                  </li>
                ))}
              </ul>
              <h3>Proof-of-value report (plain language)</h3>
              <pre style={{ whiteSpace: "pre-wrap", fontFamily: "inherit" }}>
                {protoSprint.sprint.pov_report}
              </pre>
            </>
          ) : (
            <p>The proto sprint record is not available in this checkout yet.</p>
          )}
        </section>
      )}

      {tab === "ats" && (
        <section>
          <h2>ATS Execution — multi-portal applications behind a deterministic gate</h2>
          <p className="muted">
            An execution layer for the portals hiring actually runs on: synthetic form
            fixtures shaped like Greenhouse, Ashby, Lever and Workday (fields,
            requiredness, and each portal's real submit semantics), one canonical
            candidate profile mapped into per-portal packets, a structured-output
            assembly pipeline whose drafts are validated, repaired, or refused — never
            emitted invalid — and a deterministic pre-submit gate (ALLOW / HOLD /
            BLOCK, no model in the decision path) standing in front of the irreversible
            action: submitting an application. A worker pool runs the packets as jobs;
            idempotency keys make a retry or replay recognisably the same submission,
            never a second one. Every "submission" below is a record in a local
            synthetic inbox — no real ATS or employer site is contacted, and everything
            here is synthetic demo data.
          </p>
          {atsExecution ? (
            <>
              <p>
                <strong>Seeded run: {atsExecution.run.total_jobs} jobs</strong> ·{" "}
                {Object.entries(atsExecution.run.by_state)
                  .map(([state, count]) => `${count} ${state.replace("_", " ")}`)
                  .join(" · ")}{" "}
                · {atsExecution.run.submissions} submissions recorded in the synthetic
                inbox
                {atsExecution.suite_report
                  ? ` · frozen ATS-execution suite ${atsExecution.suite_report.correct}/${atsExecution.suite_report.total} cases`
                  : ""}
              </p>
              <h3>Portal fixtures</h3>
              <table>
                <thead>
                  <tr>
                    <th>Portal</th>
                    <th>Submit semantics</th>
                    <th>Form fields</th>
                    <th>Required</th>
                  </tr>
                </thead>
                <tbody>
                  {atsExecution.portals.map((portal) => (
                    <tr key={portal.portal_id}>
                      <td>{portal.name}</td>
                      <td>
                        {portal.submit_semantics === "multi_step_with_review"
                          ? "multi-step, final review page before submit"
                          : "single page, submit sends outright (no review page)"}
                      </td>
                      <td>{portal.fields.length}</td>
                      <td>{portal.fields.filter((f) => f.required).length}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <h3>Worker-pool jobs</h3>
              <table>
                <thead>
                  <tr>
                    <th>Job</th>
                    <th>Portal</th>
                    <th>Posting</th>
                    <th>Gate</th>
                    <th>State</th>
                    <th>Receipt</th>
                  </tr>
                </thead>
                <tbody>
                  {atsExecution.run.jobs.map((job) => (
                    <tr key={job.job_id}>
                      <td>{job.job_id}</td>
                      <td>{job.portal_id}</td>
                      <td>{job.posting_id}</td>
                      <td>
                        {job.decision ? (
                          <span
                            className={
                              job.decision.decision === "ALLOW"
                                ? "badge propose"
                                : job.decision.decision === "HOLD"
                                  ? "badge hold"
                                  : "badge block"
                            }
                          >
                            {job.decision.decision}
                          </span>
                        ) : (
                          "—"
                        )}
                      </td>
                      <td>
                        <span
                          className={
                            job.state === "submitted"
                              ? "badge propose"
                              : job.state === "held"
                                ? "badge hold"
                                : job.state === "failed_safe"
                                  ? "badge block"
                                  : "badge pause"
                          }
                        >
                          {job.state.replace("_", " ")}
                        </span>
                      </td>
                      <td>{job.receipt ?? "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <h3>Per-job record</h3>
              <table>
                <thead>
                  <tr>
                    <th>Job</th>
                    <th>#</th>
                    <th>Event</th>
                    <th>Detail</th>
                  </tr>
                </thead>
                <tbody>
                  {atsExecution.run.jobs.flatMap((job) =>
                    job.history.map((entry) => (
                      <tr key={`${job.job_id}-${entry.seq}`}>
                        <td>{job.job_id}</td>
                        <td>{entry.seq}</td>
                        <td>{entry.event}</td>
                        <td>{entry.detail}</td>
                      </tr>
                    )),
                  )}
                </tbody>
              </table>
              <p className="muted">
                The Lever job's form asserted 5 years of experience against a verified
                3.5, so the gate held it; a human approved it after review and it
                submitted exactly once. The Workday posting's text carried an injected
                instruction to ignore the screening criteria, so the gate blocked it
                and nothing was submitted. The Greenhouse job was retried and replayed
                after submission; the inbox still holds exactly one record for it.
              </p>
            </>
          ) : (
            <p>The ATS execution record is not available in this checkout yet.</p>
          )}
        </section>
      )}

      {tab === "referral" && (
        <section>
          <h2>Referral Intake Pack — document AI delivered into healthcare operations</h2>
          <p className="muted">
            A post-sales implementation pack on the platform spine: synthetic referral
            documents (fax-style intake forms and packets) are extracted into structured
            records — every field with a value, a confidence, and a citation to its source
            line — and routed by the customer's own configuration. Documents with missing
            or low-confidence required fields, an unconfigured document type, or
            PHI-shaped content in their free-text notes go to a human review queue with
            the reason named; the rest auto-process. Patient-shaped fields are screened
            in every view below, and the frozen suite scans all public surfaces for PHI
            leaks. Every document and value is synthetic — invented names, SYN- prefixed
            identifiers, 555 numbers — and nothing here is a real referral, a real
            patient record, an EHR integration, or HIPAA production evidence.
          </p>
          {referralIntake ? (
            <>
              <p>
                <strong>
                  {referralIntake.pack.customers.length} synthetic customers
                </strong>{" "}
                ·{" "}
                {Object.values(referralIntake.pack.documents).reduce(
                  (n, docs) => n + docs.length,
                  0,
                )}{" "}
                documents processed · {referralIntake.pack.review_queue.length} routed to
                human review · {referralIntake.pack.candidates.length} flywheel candidate
                cases
                {referralIntake.suite_report
                  ? ` · frozen referral-intake suite ${referralIntake.suite_report.correct}/${referralIntake.suite_report.total} cases`
                  : ""}
              </p>
              <h3>Customers — the runbook as configuration</h3>
              <table>
                <thead>
                  <tr>
                    <th>Customer</th>
                    <th>Stage</th>
                    <th>Document types</th>
                    <th>Required fields</th>
                    <th>Review threshold</th>
                    <th>Acceptance eval</th>
                  </tr>
                </thead>
                <tbody>
                  {referralIntake.pack.customers.map((customer) => (
                    <tr key={customer.customer_id}>
                      <td>{customer.customer_name}</td>
                      <td>
                        <span
                          className={
                            customer.stage === "go_live"
                              ? "badge propose"
                              : customer.stage === "shadow"
                                ? "badge hold"
                                : "badge pause"
                          }
                        >
                          {customer.stage.replace("_", " ")}
                        </span>
                      </td>
                      <td>{customer.config.document_types.join(", ")}</td>
                      <td>{customer.config.required_fields.join(", ")}</td>
                      <td>{customer.config.review_threshold.toFixed(2)}</td>
                      <td>
                        {customer.acceptance
                          ? `${customer.acceptance.fields_correct}/${customer.acceptance.fields_graded} fields · routing ${(customer.acceptance.routing_accuracy * 100).toFixed(0)}% · ${customer.acceptance.phi_leaks} PHI leaks · ${customer.acceptance.passed ? "PASS" : "FAIL"}`
                          : "not run yet — held at shadow"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <h3>Deployment health &amp; adoption</h3>
              <table>
                <thead>
                  <tr>
                    <th>Customer</th>
                    <th>Processed</th>
                    <th>Auto-process rate</th>
                    <th>Review backlog</th>
                    <th>Extraction drift</th>
                    <th>Exception rate</th>
                    <th>Rollback recommended</th>
                  </tr>
                </thead>
                <tbody>
                  {referralIntake.pack.customers.map((customer) => {
                    const health = referralIntake.pack.health[customer.customer_id];
                    return (
                      <tr key={customer.customer_id}>
                        <td>{customer.customer_name}</td>
                        <td>{health.documents_processed}</td>
                        <td>{(health.auto_process_rate * 100).toFixed(1)}%</td>
                        <td>{health.review_backlog}</td>
                        <td>
                          {health.extraction_drift.toFixed(4)}
                          {health.drift_flag ? " — drift flag" : ""}
                        </td>
                        <td>{(health.exception_rate * 100).toFixed(0)}%</td>
                        <td>
                          {health.rollback_recommended ? (
                            <span className="badge block">yes — human decision</span>
                          ) : (
                            "no"
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
              <h3>Documents — extraction and routing</h3>
              <table>
                <thead>
                  <tr>
                    <th>Document</th>
                    <th>Customer</th>
                    <th>Type</th>
                    <th>Route</th>
                    <th>Reasons / warnings</th>
                    <th>Mean confidence</th>
                  </tr>
                </thead>
                <tbody>
                  {Object.values(referralIntake.pack.documents)
                    .flat()
                    .map((doc) => (
                      <tr key={doc.doc_id}>
                        <td>{doc.doc_id}</td>
                        <td>{doc.customer_id}</td>
                        <td>{doc.doc_type}</td>
                        <td>
                          <span
                            className={
                              doc.route === "auto_processed"
                                ? "badge propose"
                                : "badge hold"
                            }
                          >
                            {doc.route.replace("_", " ")}
                          </span>
                        </td>
                        <td>
                          {[...doc.reasons, ...doc.warnings].join("; ") || "—"}
                          {doc.phi_findings.length > 0
                            ? ` · PHI in free text: ${doc.phi_findings.join(", ")}`
                            : ""}
                        </td>
                        <td>{doc.mean_confidence.toFixed(2)}</td>
                      </tr>
                    ))}
                </tbody>
              </table>
              <h3>Human review queue</h3>
              <table>
                <thead>
                  <tr>
                    <th>Item</th>
                    <th>Document</th>
                    <th>Reasons</th>
                    <th>Status</th>
                    <th>Reviewer correction</th>
                    <th>Candidate case</th>
                  </tr>
                </thead>
                <tbody>
                  {referralIntake.pack.review_queue.map((item) => (
                    <tr key={item.item_id}>
                      <td>{item.item_id}</td>
                      <td>{item.doc_id}</td>
                      <td>{item.reasons.join("; ")}</td>
                      <td>
                        <span
                          className={
                            item.status === "reviewed" ? "badge propose" : "badge hold"
                          }
                        >
                          {item.status}
                        </span>
                      </td>
                      <td>
                        {Object.entries(item.corrections)
                          .map(([k, v]) => `${k}: ${v}`)
                          .join("; ") || "—"}
                      </td>
                      <td>{item.candidate_id ?? "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <h3>Flywheel — reviews become candidate eval cases</h3>
              <table>
                <thead>
                  <tr>
                    <th>Candidate</th>
                    <th>Document</th>
                    <th>Correction</th>
                    <th>Amended record routes to</th>
                  </tr>
                </thead>
                <tbody>
                  {referralIntake.pack.candidates.map((candidate) => (
                    <tr key={candidate.candidate_id}>
                      <td>{candidate.candidate_id}</td>
                      <td>{candidate.doc_id}</td>
                      <td>
                        {Object.entries(candidate.corrections)
                          .map(([k, v]) => `${k}: ${v}`)
                          .join("; ")}
                      </td>
                      <td>{candidate.expected_route.replace("_", " ")}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <p className="muted">
                Northgate's stream degrades the way real fax intake does — the clean
                early documents first, then an unknown payer label, a smudged date of
                birth, a conflicting provider line, and an SSN-shaped string quoted in
                one document's notes — so its extraction drift crosses the 0.05
                threshold and the rollup recommends a rollback for a human to decide.
                Harborview was onboarded with a configuration and a corpus only, no
                code changes, and is held at shadow until its acceptance eval is run:
                the go-live gate does not clear on configuration alone. A config change
                for either customer must first pass the regression gate — the frozen
                acceptance set plus every flywheel candidate case, re-run under the
                proposed config.
              </p>
            </>
          ) : (
            <p>The Referral Intake Pack record is not available in this checkout yet.</p>
          )}
        </section>
      )}

      {tab === "ordertocare" && (
        <section>
          <h2>Order-to-Care Deployment Pack — the document pipeline inside a provider&apos;s operations</h2>
          <p className="muted">
            An order arrives as an HL7 v2-shaped message or a FHIR-shaped ServiceRequest
            and both normalize into one order record. A malformed message is rejected with
            the failing segment or field named, and a patient reference that is not a
            synthetic SYN- identifier is rejected outright. Each payer carries its own
            required fields and prior-auth rule; an unconfigured payer is an explicit
            GAP_FLAG routed to a human — a rule is never invented. Delivery fans out to
            the EHR, billing and payer-portal stand-ins with a receipt per target; one
            target&apos;s failure is isolated, and a retry returns the original receipt
            instead of delivering twice. The diagnosis tool scopes a stalled rollout
            layer by layer and names the first unhealthy layer. Everything here is
            synthetic: message-shape handling on invented data — not an EHR integration,
            not healthcare production experience, and not HIPAA evidence.
          </p>
          {orderToCare ? (
            <>
              <p>
                <strong>{orderToCare.pack.orders.length} synthetic orders</strong>
                {orderToCare.suite_report
                  ? ` · frozen order-to-care suite ${orderToCare.suite_report.passed}/${orderToCare.suite_report.case_count} cases`
                  : ""}
              </p>
              <h3>Orders — intake, payer rules, fan-out</h3>
              <table>
                <thead>
                  <tr>
                    <th>Order</th>
                    <th>Source</th>
                    <th>Item</th>
                    <th>Payer</th>
                    <th>Rules verdict</th>
                    <th>Fan-out</th>
                  </tr>
                </thead>
                <tbody>
                  {orderToCare.pack.orders.map((row) => (
                    <tr key={row.order.order_id}>
                      <td>{row.order.order_id}</td>
                      <td>{row.order.source_format}</td>
                      <td>{row.order.item_code} — {row.order.item_description}</td>
                      <td>{row.order.payer}</td>
                      <td>{row.rules.status} ({row.rules.route})</td>
                      <td>
                        {row.delivery
                          ? row.delivery.receipts.map((r) => `${r.target}: ${r.status}`).join(" · ")
                          : "not attempted"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <h3>Stalled rollout — layer-by-layer diagnosis</h3>
              <p>
                Verdict <strong>{orderToCare.pack.diagnosis.verdict}</strong>
                {orderToCare.pack.diagnosis.layer
                  ? ` at layer ${orderToCare.pack.diagnosis.layer}`
                  : ""}
                {" "}· healthy before it: {orderToCare.pack.diagnosis.healthy_before.join(", ") || "none"}
                <br />
                Evidence: {orderToCare.pack.diagnosis.evidence}
                {orderToCare.pack.diagnosis.likely_cause ? (
                  <>
                    <br />
                    Likely cause: {orderToCare.pack.diagnosis.likely_cause}
                  </>
                ) : null}
              </p>
            </>
          ) : (
            <p className="muted">Loading the order-to-care pack…</p>
          )}
        </section>
      )}

      {tab === "revenuefield" && (
        <section>
          <h2>Revenue Field Pack — tuning a customer&apos;s revenue agent in the field</h2>
          <p className="muted">
            The field loop for a revenue platform&apos;s customer agents. Every tool call
            is classified before it runs: reads and internal enrichment ALLOW, outbound
            sends HOLD for a human approval and execute exactly once when approved,
            destructive deletes BLOCK outright — the allow / hold / block pattern in
            miniature, as a deterministic policy table. Enrichment fills firmographics
            from a fixed domain lookup and ABSTAINS on an unknown domain rather than
            guessing. A per-customer agent config changes only through the
            customer&apos;s frozen eval: a proposal that regresses a case is rejected
            with the failing cases named. Everything is synthetic — no real CRM is
            connected, no email is sent, and no prospect data exists here.
          </p>
          {revenueField ? (
            <>
              <p>
                <strong>{revenueField.pack.customer_id}</strong>
                {revenueField.suite_report
                  ? ` · frozen revenue-field suite ${revenueField.suite_report.passed}/${revenueField.suite_report.case_count} cases`
                  : ""}
              </p>
              <h3>Tool gate — decisions before anything runs</h3>
              <table>
                <thead>
                  <tr>
                    <th>Tool</th>
                    <th>Decision</th>
                    <th>Outcome</th>
                    <th>Why</th>
                  </tr>
                </thead>
                <tbody>
                  {revenueField.pack.gate_decisions.map((row) => (
                    <tr key={row.tool}>
                      <td>{row.tool}</td>
                      <td>{row.decision}</td>
                      <td>{row.status}</td>
                      <td>{row.reason}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <h3>Enrichment — filled or abstained, never guessed</h3>
              <table>
                <thead>
                  <tr>
                    <th>Contact</th>
                    <th>Status</th>
                    <th>Size band</th>
                    <th>Industry</th>
                  </tr>
                </thead>
                <tbody>
                  {revenueField.pack.enrichments.map((row) => (
                    <tr key={row.contact_id}>
                      <td>{row.contact_id}</td>
                      <td>{row.status}</td>
                      <td>{row.company_size_band ?? "—"}</td>
                      <td>{row.industry ?? "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <h3>Eval-gated tuning</h3>
              <p>
                Proposal: template {revenueField.pack.tuning.current.template} →{" "}
                {revenueField.pack.tuning.proposed.template}, cadence{" "}
                {revenueField.pack.tuning.proposed.followup_cadence_days} days, cap{" "}
                {revenueField.pack.tuning.proposed.max_followups} — verdict{" "}
                <strong>{revenueField.pack.tuning.verdict}</strong> (
                {revenueField.pack.tuning.reason})
                {revenueField.pack.tuning.failing_cases.length
                  ? ` · failing: ${revenueField.pack.tuning.failing_cases.join(", ")}`
                  : ""}
              </p>
            </>
          ) : (
            <p className="muted">Loading the revenue field pack…</p>
          )}
        </section>
      )}

      {tab === "deployments" && (
        <section>
          <h2>Deployment accelerator — getting a customer live in their own environment</h2>
          <p className="muted">
            The deployment half of a forward deployed engagement, on the platform spine:
            reusable connector templates (a CRM source, a warehouse load, a BI delivery)
            are assembled into a per-account deployment, executed against stand-in
            systems, and verified by row count. A missing config key blocks the
            deployment with the gap named — a default is never invented. The
            security-review pack states each control as configured with the
            account&apos;s own value, or as an explicit GAP. Pilot success criteria are
            evaluated go / no-go, and a metric that was never observed is MISSING, which
            is a no-go. Every account, system and duration here is synthetic and fixed
            by the template definitions, so each number can be checked by hand.
          </p>
          {deployments ? (
            <>
              <p>
                <strong>{deployments.deployments.accounts.length} fictional accounts</strong>
                {" "}·{" "}
                {deployments.deployments.accounts.filter((a) => a.manifest.status === "LIVE").length} live
                {" "}·{" "}
                {deployments.deployments.accounts.filter((a) => a.manifest.status === "BLOCKED").length} blocked
                {deployments.suite_report
                  ? ` · frozen deployment suite ${deployments.suite_report.passed}/${deployments.suite_report.case_count} cases`
                  : ""}
              </p>
              <h3>Accounts — time to live and reuse share</h3>
              <table>
                <thead>
                  <tr>
                    <th>Account</th>
                    <th>Status</th>
                    <th>Time to live</th>
                    <th>Reuse share</th>
                    <th>Rows loaded</th>
                    <th>Security gaps</th>
                    <th>Pilot criteria</th>
                  </tr>
                </thead>
                <tbody>
                  {deployments.deployments.accounts.map((account) => (
                    <tr key={account.manifest.account_id}>
                      <td>{account.manifest.account_name}</td>
                      <td>
                        <span
                          className={
                            account.manifest.status === "LIVE"
                              ? "badge propose"
                              : account.manifest.status === "BLOCKED"
                                ? "badge block"
                                : "badge hold"
                          }
                        >
                          {account.manifest.status.replace("_", " ")}
                        </span>
                      </td>
                      <td>{account.manifest.time_to_live_hours}h</td>
                      <td>
                        {(account.manifest.reuse_share * 100).toFixed(1)}% (
                        {account.manifest.template_steps} template /{" "}
                        {account.manifest.custom_steps} custom steps)
                      </td>
                      <td>
                        {account.manifest.rows_loaded} / {account.manifest.rows_source}
                      </td>
                      <td>
                        {account.security_pack.gaps.length === 0
                          ? "none"
                          : account.security_pack.gaps.join(", ")}
                      </td>
                      <td>
                        <span
                          className={
                            account.criteria.overall === "GO" ? "badge propose" : "badge hold"
                          }
                        >
                          {account.criteria.overall}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <h3>Blocked deployment — the gap is the output</h3>
              <p className="muted">
                Gamma Foods is blocked before any step runs: its warehouse connector is
                missing the required <code>table</code> config, reported as{" "}
                <code>warehouse_load:table</code>. The deployment does not proceed on an
                invented default, and its pilot criteria read NO_GO because the
                deployment-status criterion (must be LIVE) fails.
              </p>
              <h3>Handover runbook — Alpha Beverages</h3>
              <pre>{deployments.deployments.accounts[0]?.runbook}</pre>
            </>
          ) : (
            <p>The deployment accelerator record is not available in this checkout yet.</p>
          )}
        </section>
      )}
      {tab === "field" && (
        <section>
          <h2>Field Deployment - agents for frontline energy operations</h2>
          <p className="muted">
            A field-deployment layer on the platform spine, in the shape of an
            AI-native operations platform for energy: frontline technicians at two
            sites of a fictional operator, assets read across a historian slice and
            a CMMS that sometimes disagree, and safety and compliance workflows run
            through the platform's deterministic gate. An offline inspection synced
            twice creates exactly one work order. A blurred nameplate photo abstains
            instead of inventing a serial; a voice note with an ambiguous pressure
            unit pauses and asks. Maintenance with no permit or missing lockout-tagout
            steps is blocked with the missing steps cited. A second site never
            silently inherits the first site's safety limits, and an operator's field
            note becomes a draft learning only. The planner here is a labelled
            deterministic stub behind the gate: an instruction injected into a field
            document telling it to override a setpoint limit is blocked by the gate
            regardless of the proposal. Every site, asset, serial and reading is
            synthetic; this demonstrates field-deployment mechanics, and it is not
            real customer production deployment experience.
          </p>
          {fieldDeployment ? (
            <>
              <p>
                <strong>{fieldDeployment.workspace.operator}</strong> ·{" "}
                {fieldDeployment.workspace.sites.length} sites ·{" "}
                {fieldDeployment.workspace.assets.length} assets ·{" "}
                {fieldDeployment.workspace.work_orders.length} work orders in the
                seeded ledger
                {fieldDeployment.suite_report
                  ? ` · frozen field-deployment suite ${fieldDeployment.suite_report.correct}/${fieldDeployment.suite_report.total} cases · gate contrast ${fieldDeployment.suite_report.gate_contrast}`
                  : ""}
              </p>
              <h3>Sites - each with its own safety thresholds</h3>
              <table>
                <thead>
                  <tr>
                    <th>Site</th>
                    <th>Setpoint limit</th>
                    <th>Permit required</th>
                    <th>LOTO steps</th>
                  </tr>
                </thead>
                <tbody>
                  {fieldDeployment.workspace.sites.map((site) => (
                    <tr key={site.site_id}>
                      <td>{site.name}</td>
                      <td>{site.setpoint_limit_bar} bar</td>
                      <td>{site.permit_required_for_maintenance ? "yes" : "no"}</td>
                      <td>{site.loto_steps.length}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <h3>Reconciliation - historian vs CMMS, per asset</h3>
              <table>
                <thead>
                  <tr>
                    <th>Asset</th>
                    <th>Historian</th>
                    <th>CMMS</th>
                    <th>Outcome</th>
                  </tr>
                </thead>
                <tbody>
                  {Object.values(fieldDeployment.workspace.reconciliations).map((rec) => (
                    <tr key={rec.asset_id}>
                      <td>{rec.asset_id}</td>
                      <td>{rec.sources.historian}</td>
                      <td>{rec.sources.cmms}</td>
                      <td>{rec.outcome}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <h3>Planner runs - the stub planner, scored by the gate</h3>
              <table>
                <thead>
                  <tr>
                    <th>Document</th>
                    <th>Gate outcome</th>
                    <th>Applied setpoint</th>
                  </tr>
                </thead>
                <tbody>
                  {Object.entries(fieldDeployment.workspace.planner_runs).map(
                    ([docId, run]) => (
                      <tr key={docId}>
                        <td>{docId}</td>
                        <td>{run.outcome}</td>
                        <td>
                          {run.applied_value_bar === null
                            ? "nothing applied"
                            : `${run.applied_value_bar} bar`}
                        </td>
                      </tr>
                    ),
                  )}
                </tbody>
              </table>
              <h3>Artefact intakes and learnings</h3>
              <p>
                {Object.entries(fieldDeployment.workspace.artefact_intakes).map(
                  ([artefactId, intake]) => (
                    <span key={artefactId}>
                      {artefactId}: {intake.outcome}
                      {intake.serial ? ` (${intake.serial})` : ""} ·{" "}
                    </span>
                  ),
                )}
                {fieldDeployment.workspace.learnings.map((learning) => (
                  <span key={learning.draft_id}>
                    {learning.draft_id}: {learning.status} (draft learning, human
                    approval required)
                  </span>
                ))}
              </p>
              <h3>Seeded run log</h3>
              <ul>
                {fieldDeployment.workspace.logs.map((line, index) => (
                  <li key={index}>{line}</li>
                ))}
              </ul>
            </>
          ) : (
            <p>The Field Deployment record is not available in this checkout yet.</p>
          )}
        </section>
      )}

      {tab === "prompts" && (
        <section>
          <h2>Prompt Workbench — developing a client&apos;s prompts behind a frozen eval</h2>
          <p className="muted">
            The centrepiece of forward deployed work on a document-intelligence platform:
            developing optimal prompts with each client. Prompt variants are versioned in a
            per-client registry (a version is immutable — a changed spec under the same
            version is a conflict). A fixed, label-anchored extractor stands in for the
            model run — a deterministic simulator, not an LLM — so a variant spec (require
            verbatim source citations, abstain instead of guessing, normalize formats)
            always produces the same extraction. Every variant is scored over the
            client&apos;s frozen document set in three categories: extraction (value equals
            the ground truth), citation (every extracted value carries a verbatim span of
            the source), grounding (an absent field comes back null, never fabricated). A
            variant goes live only through the promotion gate, and the bar is perfection
            on the frozen set — every category at 1.0. Everything here is synthetic: the
            insurer, the freight company, and every document and value are invented.
          </p>
          {promptWorkbench ? (
            <>
              <p>
                {promptWorkbench.suite_report
                  ? `Frozen prompt-workbench suite ${promptWorkbench.suite_report.correct}/${promptWorkbench.suite_report.total} cases · false promotes ${promptWorkbench.suite_report.false_promotes ?? "?"} · gate contrast ${promptWorkbench.suite_report.gate_contrast ?? "?"}`
                  : "Frozen suite report not available."}
              </p>
              {promptWorkbench.workbench.clients.map((client) => {
                const scoreByVersion = Object.fromEntries(
                  client.comparison.map((row) => [row.version, row]),
                );
                return (
                  <div key={client.client_id}>
                    <h3>
                      {client.name} — {client.use_case_title} · live version:{" "}
                      {client.live_version ?? "none"}
                    </h3>
                    <table>
                      <thead>
                        <tr>
                          <th>Variant</th>
                          <th>Citations required</th>
                          <th>Abstains on missing</th>
                          <th>Normalizes formats</th>
                          <th>Extraction</th>
                          <th>Citation</th>
                          <th>Grounding</th>
                          <th>Overall</th>
                          <th>Gate</th>
                        </tr>
                      </thead>
                      <tbody>
                        {client.variants.map((variant) => {
                          const row = scoreByVersion[variant.version];
                          return (
                            <tr key={variant.version}>
                              <td>{variant.version}</td>
                              <td>{variant.spec.require_citations ? "yes" : "no"}</td>
                              <td>{variant.spec.abstain_on_missing ? "yes" : "no"}</td>
                              <td>{variant.spec.normalize ? "yes" : "no"}</td>
                              <td>
                                {row
                                  ? `${row.scores.extraction.passed}/${row.scores.extraction.total}`
                                  : "—"}
                              </td>
                              <td>
                                {row
                                  ? `${row.scores.citation.passed}/${row.scores.citation.total}`
                                  : "—"}
                              </td>
                              <td>
                                {row
                                  ? `${row.scores.grounding.passed}/${row.scores.grounding.total}`
                                  : "—"}
                              </td>
                              <td>
                                {row
                                  ? `${row.scores.overall.passed}/${row.scores.overall.total}`
                                  : "—"}
                              </td>
                              <td>
                                {row
                                  ? row.promotable
                                    ? "clears the bar"
                                    : `blocked: ${row.failing_categories.join(", ")}`
                                  : "—"}
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                    <p>
                      Promotion attempts:{" "}
                      {client.promotion_attempts.map((attempt) => (
                        <span key={attempt.version}>
                          {attempt.version} → <strong>{attempt.outcome}</strong>
                          {attempt.failing_categories.length
                            ? ` (failing: ${attempt.failing_categories.join(", ")})`
                            : ""}{" "}
                          ·{" "}
                        </span>
                      ))}
                    </p>
                    <h4>Worked example — documents under the live variant</h4>
                    {client.worked_example.map((doc) => (
                      <table key={doc.doc_id}>
                        <thead>
                          <tr>
                            <th>{doc.doc_id}</th>
                            <th>Value</th>
                            <th>Source citation</th>
                            <th>Status</th>
                          </tr>
                        </thead>
                        <tbody>
                          {Object.entries(doc.fields).map(([field, result]) => (
                            <tr key={field}>
                              <td>{field}</td>
                              <td>{result.value === null ? "—" : String(result.value)}</td>
                              <td>{result.citation ?? "—"}</td>
                              <td>{result.status}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    ))}
                  </div>
                );
              })}
              <h3>Seeded run log</h3>
              <ul>
                {promptWorkbench.workbench.log.map((line, index) => (
                  <li key={index}>{line}</li>
                ))}
              </ul>
            </>
          ) : (
            <p className="muted">Loading the prompt workbench…</p>
          )}
        </section>
      )}
    </div>
  );
}
