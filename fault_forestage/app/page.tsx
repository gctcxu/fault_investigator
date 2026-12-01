"use client";

import { FormEvent, useEffect, useState } from "react";
import { AlertIcon, CheckIcon, ChevronIcon, ClockIcon, CpuIcon, MemoryIcon, PulseIcon, SearchIcon, TerminalIcon } from "./icons";
import type { IncidentType, Investigation } from "./types";

const INCIDENT_API = process.env.NEXT_PUBLIC_INCIDENT_API_URL ?? "http://localhost:8081";
const FAULT_AGENT = process.env.NEXT_PUBLIC_FAULT_AGENT_URL ?? "http://localhost:8080";

const fallbackTypes: IncidentType[] = [
  { id: "oom", name: "Out of Memory", description: "突破容器記憶體上限，觸發 OOMKilled 與重啟。", enabled: true, risk: "high" },
  { id: "cpu", name: "CPU Saturation", description: "建立持續的 CPU 壓力，驗證 throttling 與告警。", enabled: false, risk: "medium" },
  { id: "latency", name: "High Latency", description: "對付款路徑注入延遲，觀察服務品質下降。", enabled: false, risk: "medium" },
  { id: "error-rate", name: "Error Burst", description: "短時間產生大量 5xx，驗證錯誤率診斷。", enabled: false, risk: "low" },
];

function incidentIcon(id: string) {
  if (id === "oom") return <MemoryIcon />;
  if (id === "cpu") return <CpuIcon />;
  if (id === "latency") return <ClockIcon />;
  return <AlertIcon />;
}

export default function Home() {
  const [types, setTypes] = useState(fallbackTypes);
  const [selected, setSelected] = useState("oom");
  const [namespace, setNamespace] = useState("fault-lab");
  const [pod, setPod] = useState("payment-api");
  const [command, setCommand] = useState("請調查 payment-api 為什麼一直重啟，確認是否發生 OOM，並提供修復建議。");
  const [injecting, setInjecting] = useState(false);
  const [investigating, setInvestigating] = useState(false);
  const [incidentNotice, setIncidentNotice] = useState<string>();
  const [error, setError] = useState<string>();
  const [result, setResult] = useState<Investigation>();

  useEffect(() => {
    fetch(`${INCIDENT_API}/api/v1/incidents/types`)
      .then((response) => response.ok ? response.json() : Promise.reject())
      .then(setTypes)
      .catch(() => undefined);
  }, []);

  async function inject() {
    setInjecting(true);
    setError(undefined);
    setIncidentNotice(undefined);
    try {
      const response = await fetch(`${INCIDENT_API}/api/v1/incidents/${selected}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ namespace, target: pod, requested_by: "fault-forestage" }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail ?? "事件建立失敗");
      setIncidentNotice(`${data.id} 已送出。Pod 預計在 10–30 秒內出現記憶體壓力。`);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "無法連線 incident-api");
    } finally {
      setInjecting(false);
    }
  }

  async function investigate(event: FormEvent) {
    event.preventDefault();
    setInvestigating(true);
    setError(undefined);
    try {
      const response = await fetch(`${FAULT_AGENT}/api/v1/investigations`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ query: command, namespace, pod, lookback_minutes: 15 }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail?.[0]?.msg ?? data.detail ?? "調查失敗");
      setResult(data);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "無法連線 fault-agent");
    } finally {
      setInvestigating(false);
    }
  }

  return (
    <main>
      <header className="topbar">
        <div className="brand"><span className="brand-mark"><PulseIcon /></span><span>FAULTLINE</span></div>
        <div className="cluster-state"><span className="live-dot" />LAB CLUSTER <strong>CONNECTED</strong></div>
        <div className="context">namespace / <b>{namespace}</b></div>
      </header>

      <div className="shell">
        <aside>
          <p className="eyebrow">CONTROL PLANE</p>
          <nav>
            <a className="active" href="#inject"><PulseIcon /> Incident lab</a>
            <a href="#investigate"><SearchIcon /> AI investigation</a>
            <a href="#evidence"><TerminalIcon /> Evidence</a>
          </nav>
          <div className="aside-note">
            <span>ACTIVE TARGET</span>
            <strong>{pod}</strong>
            <small>{namespace} · Kubernetes</small>
          </div>
        </aside>

        <section className="workspace">
          <div className="hero">
            <div>
              <p className="eyebrow">KUBERNETES INCIDENT WORKBENCH</p>
              <h1>Break it on purpose.<br /><em>Understand it completely.</em></h1>
            </div>
            <div className="hero-meta">
              <span>ENVIRONMENT</span><b>Isolated fault lab</b>
              <span>OBSERVABILITY</span><b>Loki · Prometheus · K8s</b>
            </div>
          </div>

          <section id="inject" className="section-block">
            <div className="section-heading">
              <div><p className="step">01 / INJECT</p><h2>選擇異常情境</h2></div>
              <p>所有實驗只允許在 <code>fault-lab</code> namespace 執行。</p>
            </div>
            <div className="incident-grid">
              {types.map((item) => (
                <button key={item.id} className={`incident-card ${selected === item.id ? "selected" : ""}`} disabled={!item.enabled} onClick={() => setSelected(item.id)}>
                  <span className="card-top"><i>{incidentIcon(item.id)}</i><small>{item.enabled ? `${item.risk} risk` : "coming soon"}</small></span>
                  <strong>{item.name}</strong>
                  <p>{item.description}</p>
                  <span className="card-action">{item.enabled ? "SELECT SCENARIO" : "NOT AVAILABLE"}<ChevronIcon /></span>
                </button>
              ))}
            </div>
            <div className="target-row">
              <label>Namespace<input value={namespace} onChange={(event) => setNamespace(event.target.value)} /></label>
              <label>Pod / app label<input value={pod} onChange={(event) => setPod(event.target.value)} /></label>
              <button className="danger-button" onClick={inject} disabled={injecting || selected !== "oom"}>
                <AlertIcon />{injecting ? "正在建立事件…" : "注入 OOM 異常"}
              </button>
            </div>
            {incidentNotice && <div className="notice success"><CheckIcon />{incidentNotice}</div>}
          </section>

          <section id="investigate" className="section-block investigator">
            <div className="section-heading">
              <div><p className="step">02 / INVESTIGATE</p><h2>交給 AI SRE 調查</h2></div>
              <p>Agent 會同步查詢三個訊號來源，再做交叉判讀。</p>
            </div>
            <form onSubmit={investigate}>
              <div className="prompt-box">
                <span className="prompt-icon"><TerminalIcon /></span>
                <textarea aria-label="調查命令" value={command} onChange={(event) => setCommand(event.target.value)} rows={4} />
                <div className="prompt-footer">
                  <span><kbd>LOKI</kbd><kbd>PROMETHEUS</kbd><kbd>KUBERNETES</kbd></span>
                  <button type="submit" disabled={investigating || command.trim().length < 3}><SearchIcon />{investigating ? "收集證據中…" : "開始調查"}</button>
                </div>
              </div>
            </form>
            {error && <div className="notice error"><AlertIcon />{error}</div>}
          </section>

          {result && <InvestigationReport result={result} />}
        </section>
      </div>
    </main>
  );
}

function InvestigationReport({ result }: { result: Investigation }) {
  return (
    <section id="evidence" className="report">
      <div className="report-header">
        <div><p className="step">03 / FINDINGS</p><h2>調查結果</h2></div>
        <div className="report-id"><span>{result.investigation_id}</span><small>{result.analysis_mode.toUpperCase()} ANALYSIS</small></div>
      </div>
      <div className="verdict">
        <div className={`severity ${result.severity}`}><AlertIcon /><span>{result.severity}</span></div>
        <div><span className="label">AGENT VERDICT</span><p>{result.summary}</p></div>
        <div className="confidence"><strong>{Math.round(result.confidence * 100)}%</strong><span>CONFIDENCE</span></div>
      </div>
      <div className="report-columns">
        <article>
          <h3>可能原因</h3>
          <ol>{result.probable_causes.map((item, index) => <li key={item}><span>{String(index + 1).padStart(2, "0")}</span>{item}</li>)}</ol>
        </article>
        <article>
          <h3>建議處置</h3>
          <ul>{result.recommendations.map((item) => <li key={item}><CheckIcon />{item}</li>)}</ul>
        </article>
      </div>
      <div className="evidence-panel">
        <div className="evidence-title"><h3>證據鏈</h3><span>{result.evidence.length} QUERIES</span></div>
        {result.evidence.map((item) => (
          <details key={`${item.source}-${item.title}`} open={item.status === "warning"}>
            <summary>
              <span className={`source source-${item.source}`}>{item.source}</span>
              <b>{item.title}</b>
              <span className={`evidence-status ${item.status}`}>{item.status}</span>
              <ChevronIcon />
            </summary>
            <div className="evidence-body">
              <p>{item.summary}</p>
              {item.query && <code>{item.query}</code>}
              {item.samples.length > 0 && <pre>{item.samples.join("\n")}</pre>}
            </div>
          </details>
        ))}
      </div>
    </section>
  );
}
