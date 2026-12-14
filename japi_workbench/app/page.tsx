"use client";

import {
  Activity, ArrowDownToLine, ArrowRight, ArrowUpFromLine, Braces, Check, ChevronDown,
  CircleAlert, CircleHelp, Code2, Eye, EyeOff, FileJson, FlaskConical, GitCompareArrows, GitFork,
  Globe2, LockKeyhole, Play, Plus, Search, Settings2, Square, UploadCloud, X,
} from "lucide-react";
import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import {
  baseDefault, comparisonMode, demoSource, download, inspect, modes, outcomeLabels, outcomes, post, presetOf, readEvents, resultsReport, summarizeResults,
  type CaseInfo, type CaseResult, type CaseSource, type HeadersRow, type Outcome,
  type Preset, type Rule, type RunSnapshot, type SideResponse, type Targets,
} from "../lib/workbench";
import { formatJson } from "../lib/format-json";
import { gitLabApiUrl, type GitLabLocation } from "../lib/gitlab";
import { RuleEditor } from "./rule-editor";

type ModalName = "gitlab" | "base" | "case" | "export" | "export-results";
type Filter = "all" | Outcome;
type HeaderField = HeadersRow & { revealed?: boolean };

const errorText = (error: unknown) => error instanceof Error ? error.message : "操作失敗。";
const caseSourceName = (source: CaseSource) => ({ file: "本機檔案", gitlab: "GitLab", demo: "內建範例" })[source.type];
const outcomeIcon = { same: Check, different: GitCompareArrows, inconclusive: CircleHelp };

function Modal({ title, description, onClose, wide, children }: {
  title: string; description?: string; onClose: () => void; wide?: boolean; children: ReactNode;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => { dialog.current?.showModal(); }, []);
  return <dialog ref={dialog} className={wide ? "dialog wide" : "dialog"} aria-labelledby="dialog-title" onClose={onClose}>
    <header className="dialog-header">
      <div><h2 id="dialog-title">{title}</h2>{description && <p>{description}</p>}</div>
      <button type="button" className="icon-button" aria-label="關閉" onClick={onClose}><X size={19} /></button>
    </header>
    {children}
  </dialog>;
}

function Status({ result }: { result?: CaseResult }) {
  if (!result) return <span className="status pending">待執行</span>;
  const Icon = outcomeIcon[result.outcome];
  return <span className={"status " + result.outcome}><Icon size={13} />{outcomeLabels[result.outcome]}</span>;
}

function ResultExport({ counts, onExport }: {
  counts: Record<Outcome, number>;
  onExport: (selection: Outcome[]) => void;
}) {
  const [selected, setSelected] = useState<Outcome[]>(outcomes);
  const all = selected.length === outcomes.length;
  const total = outcomes.reduce((sum, key) => sum + counts[key], 0);
  const count = selected.reduce((sum, key) => sum + counts[key], 0);

  return <form className="form-stack" onSubmit={event => {
    event.preventDefault();
    if (count) onExport(selected);
  }}>
    <fieldset className="export-options" aria-label="要匯出的結果狀態">
      <label className="export-option">
        <input type="checkbox" checked={all} ref={input => { if (input) input.indeterminate = !all && selected.length > 0; }}
          onChange={event => setSelected(event.target.checked ? outcomes : [])} />
        全部 <span className="tab-count">{total}</span>
      </label>
      {outcomes.map(key => <label key={key} className="export-option">
        <input type="checkbox" checked={selected.includes(key)} onChange={event => {
          setSelected(event.target.checked ? [...selected, key] : selected.filter(item => item !== key));
        }} />
        {outcomeLabels[key]} <span className="tab-count">{counts[key]}</span>
      </label>)}
    </fieldset>
    <div className="form-actions"><button className="button primary" disabled={count === 0}>
      <ArrowDownToLine size={16} />下載 JSON（{count} 筆）
    </button></div>
  </form>;
}

function ResponsePanel({ side, response, body }: { side: "a" | "b"; response: SideResponse; body: string | null }) {
  return <section className="response-panel">
    <header><span className={"side-letter " + side}>{side.toUpperCase()}</span><strong>回應 {side.toUpperCase()}</strong>
      <span className={response.status_matches_spec === false ? "http-status mismatch" : "http-status"}>{response.status ?? "—"}</span>
      {response.elapsed_ms !== null && <span className="response-time">{Math.round(response.elapsed_ms)} ms</span>}
    </header>
    {response.error && <p className="inline-error">{response.error === "blocked: requires --allow-mutation" ? "需要啟用可能改變資料的方法。" : response.error}</p>}
    {response.status_matches_spec === false && <p className="inline-error">HTTP 狀態碼不符合案例預期。</p>}
    {response.headers && Object.keys(response.headers).length > 0 && <details>
      <summary>回應 Headers</summary>
      <pre>{Object.entries(response.headers).map(([key, value]) => key + ": " + value).join("\n")}</pre>
    </details>}
    <pre className="body-preview">{body === "" ? "（空回應）" : body ?? "（二進位內容）"}</pre>
    {response.preview_truncated && <p className="field-note">回應預覽已截短。</p>}
  </section>;
}

function ResultDetail({ result }: { result: CaseResult }) {
  const [format, setFormat] = useState(true);
  const preview = (side: SideResponse) => side.body !== null && !side.preview_truncated ? formatJson(side.body) : null;
  const formattedA = preview(result.a);
  const formattedB = preview(result.b);
  const canFormat = formattedA !== null || formattedB !== null;

  function differenceText(value: unknown) {
    const raw = String(value ?? "—");
    const structured = format && /^[\s]*[\[{]/.test(raw) ? formatJson(raw) : null;
    return structured ? <pre>{structured}</pre> : raw;
  }

  return <div className="result-detail">
    <div className="detail-status"><Status result={result} />
      {result.suppressed_by_policy && <span className="field-note">套用規則後一致，原始 JSON 有差異</span>}
      {result.quality_confidence === "low" && <span className="status inconclusive"><CircleAlert size={13} />低信心案例</span>}
    </div>
    {!!result.quality_warnings?.length && <details className="rule-help">
      <summary>案例品質警示</summary>
      <ul>{result.quality_warnings.map((warning, index) => <li key={index}>{warning.code} {warning.path} {warning.message}</li>)}</ul>
    </details>}
    {result.differences.length > 0 && <div className="difference-scroll"><table className="differences">
      <thead><tr><th>差異位置</th><th>A · 基準</th><th>B · 對照</th></tr></thead>
      <tbody>{result.differences.map((difference, index) => <tr key={index}>
        <td><code>{difference.path}</code></td>
        {difference.error ? <td colSpan={2}>{difference.error}</td> : <>
          <td>{differenceText(difference.a ?? difference.a_sha256)}</td>
          <td>{differenceText(difference.b ?? difference.b_sha256)}</td>
        </>}
      </tr>)}</tbody>
    </table></div>}
    <div className="response-toolbar">
      <h3>A/B 回應內容</h3>
      {canFormat && <div className="tabs response-view" aria-label="回應顯示方式">
        <button type="button" className={format ? "active" : ""} aria-pressed={format} onClick={() => setFormat(true)}>格式化 JSON</button>
        <button type="button" className={format ? "" : "active"} aria-pressed={!format} onClick={() => setFormat(false)}>原始內容</button>
      </div>}
    </div>
    <div className="response-grid">
      <ResponsePanel side="a" response={result.a} body={format ? formattedA ?? result.a.body : result.a.body} />
      <ResponsePanel side="b" response={result.b} body={format ? formattedB ?? result.b.body : result.b.body} />
    </div>
  </div>;
}

export default function Workbench() {
  const uploadInput = useRef<HTMLInputElement>(null);
  const presetInput = useRef<HTMLInputElement>(null);
  const controller = useRef<AbortController | null>(null);
  const [source, setSource] = useState("");
  const [info, setInfo] = useState<CaseSource | null>(null);
  const [cases, setCases] = useState<CaseInfo[]>([]);
  const [targets, setTargets] = useState<Targets>({ a: "", b: "" });
  const [headers, setHeaders] = useState<HeaderField[]>([]);
  const [baseRule, setBaseRule] = useState<Rule>(baseDefault);
  const [overrides, setOverrides] = useState<Record<string, Rule>>({});
  const [allowMutation, setAllowMutation] = useState(false);
  const [results, setResults] = useState<CaseResult[]>([]);
  const [snapshot, setSnapshot] = useState<RunSnapshot | null>(null);
  const [working, setWorking] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [dialogError, setDialogError] = useState("");
  const [notice, setNotice] = useState("");
  const [modal, setModal] = useState<ModalName | null>(null);
  const [selected, setSelected] = useState<CaseInfo | null>(null);
  const [filter, setFilter] = useState<Filter>("all");
  const [search, setSearch] = useState("");
  const [includeValues, setIncludeValues] = useState(true);
  const [git, setGit] = useState({ fileUrl: "", token: "" });
  const [dragging, setDragging] = useState(false);

  const mode = comparisonMode(baseRule.mode);
  const byId = new Map(results.map(result => [result.case_id, result]));
  const summary = summarizeResults(results, cases.length);
  const requestHeaders = headers.map(({ scope, name, value, needs_value }) => ({ scope, name, value, needs_value }));
  const visible = cases.filter(item => {
    if (filter !== "all" && byId.get(item.case_id)?.outcome !== filter) return false;
    return [item.path, item.method, item.case_id].some(text => text.toLowerCase().includes(search.trim().toLowerCase()));
  });
  const busy = working || loading;
  const ready = !!cases.length && !!targets.a.trim() && !!targets.b.trim();
  const writeCases = cases.filter(item => !item.blocked_reason && !["GET", "HEAD", "OPTIONS"].includes(item.method)).length;

  function open(name: ModalName) {
    setDialogError("");
    setModal(name);
  }

  function close() {
    setModal(null);
    setGit(current => ({ ...current, token: "" }));
  }

  function installCases(content: string, sourceInfo: CaseSource, upcoming: CaseInfo[]) {
    setSource(content);
    setInfo(sourceInfo);
    setCases(upcoming);
    setResults([]);
    setSnapshot(null);
    setOverrides({});
    setFilter("all");
    setSearch("");
    setSelected(null);
    setNotice("已匯入 " + upcoming.length + " 筆案例。");
  }

  async function importCases(file?: File) {
    if (!file || busy) return;
    setLoading(true);
    setError("");
    setNotice("");
    try {
      if (file.size > 4 * 1024 * 1024) throw new Error("案例檔超過 4 MiB。");
      const content = new TextDecoder("utf-8", { fatal: true }).decode(await file.arrayBuffer());
      installCases(content, { type: "file", name: file.name }, await inspect(content));
    } catch (error) { setError(errorText(error)); }
    finally { setLoading(false); }
  }

  async function importGit(event: FormEvent) {
    event.preventDefault();
    setDialogError("");
    setError("");
    setLoading(true);
    try {
      const response = await post({ action: "gitlab", fileUrl: git.fileUrl, token: git.token });
      const { source: content, location }: { source: string; location: GitLabLocation } = await response.json();
      installCases(content, {
        type: "gitlab", name: location.filePath, gitlab: location,
      }, await inspect(content));
      close();
    } catch (error) { setDialogError(errorText(error)); }
    finally { setLoading(false); }
  }

  async function loadDemo() {
    setLoading(true);
    setError("");
    try {
      const cases = await inspect(demoSource);
      installCases(demoSource, { type: "demo", name: "demo-cases.jsonl" }, cases);
      setTargets({ a: window.location.origin + "/api/demo/a", b: window.location.origin + "/api/demo/b" });
      setBaseRule(baseDefault);
      setOverrides({ "demo-product": { ignore_paths: ["$.updatedAt"] } });
      setHeaders([]);
      setAllowMutation(false);
    } catch (error) { setError(errorText(error)); }
    finally { setLoading(false); }
  }

  async function importPreset(file?: File) {
    if (!file || busy) return;
    setLoading(true);
    setError("");
    try {
      if (file.size > 32 * 1024 * 1024) throw new Error("設定檔大小超過 32 MiB。");
      const preset = presetOf(JSON.parse(await file.text()));
      const upcoming = await inspect(preset.source.casesJsonl);
      if (Object.keys(preset.overrides).some(id => !upcoming.some(item => item.case_id === id))) {
        throw new Error("設定裡的單筆規則對應到不存在的案例。");
      }
      const location = preset.source.info.gitlab;
      const fileUrl = location ? gitLabApiUrl(location).toString() : "";
      installCases(preset.source.casesJsonl, preset.source.info, upcoming);
      setGit({ fileUrl, token: "" });
      setTargets(preset.targets);
      setHeaders(preset.headers);
      setBaseRule(preset.baseRule);
      setOverrides(preset.overrides);
      setAllowMutation(false);
      setNotice("已匯入整包設定，包含 " + upcoming.length + " 筆案例。");
    } catch (error) { setError(errorText(error)); }
    finally { setLoading(false); }
  }

  function exportPreset() {
    if (!info) return;
    const preset: Preset = {
      kind: "japi-workbench-preset", version: 1, source: { info, casesJsonl: source }, targets, baseRule, overrides,
      headers: requestHeaders.filter(row => row.name || row.value).map(row => {
        const safe = includeValues || /^env:[A-Za-z_][A-Za-z_0-9]*$/.test(row.value);
        return safe || !row.value ? row : { ...row, value: "", needs_value: true };
      }),
    };
    download("japi-workbench-preset.json", preset);
    close();
    setNotice("已匯出整包設定。");
  }

  async function run() {
    if (!info || !ready || busy) return;
    const abort = new AbortController();
    controller.current = abort;
    const startedAt = new Date().toISOString();
    const sourceInfo = info;
    let done = false;
    setError("");
    setNotice("");
    setWorking(true);
    setResults([]);
    setSnapshot(null);
    setFilter("all");
    setSearch("");

    try {
      const response = await post({
        action: "run", source, targets: { a: targets.a.trim(), b: targets.b.trim() },
        headers: requestHeaders, baseRule, overrides, allowMutation,
      }, abort.signal);
      await readEvents(response, event => {
        if (event.type === "ready") {
          setSnapshot({
            targets: event.targets, policy: event.policy, overrides: event.overrides,
            startedAt, completed: false, source: sourceInfo, allowMutation,
          });
        } else if (event.type === "result") {
          setResults(current => [...current, event.result]);
        } else if (event.type === "done") {
          done = true;
          setSnapshot(current => current && { ...current, completed: true });
        }
      });
      if (!done && !abort.signal.aborted) throw new Error("執行提前結束，已保留收到的結果。");
      setNotice(abort.signal.aborted ? "已停止執行。" : "A/B 比對已完成。");
    } catch (error) {
      if (abort.signal.aborted) setNotice("已停止執行。");
      else setError(errorText(error));
    } finally {
      setWorking(false);
      controller.current = null;
    }
  }

  function exportResults(selection: Outcome[]) {
    if (!snapshot) return;
    const report = resultsReport(snapshot, results, selection, cases.length);
    if (!report) return;
    download("japi-diff.json", report);
    close();
    setNotice("已匯出 " + report.summary.executed + " 筆比對結果。");
  }

  function updateHeader(index: number, patch: Partial<HeaderField>) {
    setHeaders(current => current.map((row, i) => i === index ? { ...row, ...patch } : row));
  }

  return <>
    <header className="topbar">
      <div className="topbar-inner">
        <div className="brand"><span className="brand-mark"><GitCompareArrows size={19} /></span>
          <span>JAPI <b>Workbench</b></span>
        </div>
        <div className="top-actions">
          <button className="button top-button" disabled={busy} onClick={() => presetInput.current?.click()}><ArrowUpFromLine size={16} />匯入設定</button>
          <button className="button top-button top-export" disabled={busy || !info} onClick={() => { setIncludeValues(true); open("export"); }}>
            <ArrowDownToLine size={16} />匯出設定
          </button>
        </div>
      </div>
    </header>

    <main className="workspace">
      <div className="page-heading">
        <div><h1>A/B 回應比對</h1><p>在兩個環境重播同一批 API 案例，檢查回應差異。</p></div>
        <div className="run-actions">
          {working ? <button className="button" onClick={() => controller.current?.abort()}><Square size={15} />停止執行</button>
            : <button className="button primary run-button" disabled={!ready || busy} onClick={run}><Play size={16} fill="currentColor" />執行比對</button>}
        </div>
      </div>
      {error && <div className="banner error-banner" role="alert"><CircleAlert size={17} /><span>{error}</span><button className="icon-button" aria-label="關閉錯誤訊息" onClick={() => setError("")}><X size={16} /></button></div>}
      {notice && <div className="banner notice-banner" role="status"><Check size={17} /><span>{notice}</span><button className="icon-button" aria-label="關閉提示訊息" onClick={() => setNotice("")}><X size={16} /></button></div>}

      <div className="workbench-grid">
        <aside className="settings-card surface">
          <div className="panel-heading"><Settings2 size={19} /><h2>執行設定</h2></div>
          <fieldset disabled={busy}>
            <section className="setting-section">
              <h3><FileJson size={16} />案例來源</h3>
              <div className={"file-drop" + (dragging ? " dragging" : "")} onDragOver={event => { event.preventDefault(); setDragging(!busy); }}
                onDragLeave={() => setDragging(false)} onDrop={event => { event.preventDefault(); setDragging(false); void importCases(event.dataTransfer.files[0]); }}>
                <button className="drop-trigger" onClick={() => uploadInput.current?.click()}>
                  <span className="upload-icon">{info ? <FileJson size={17} /> : <UploadCloud size={17} />}</span>
                  <span className="drop-copy">
                    <strong>{info?.name ?? "上傳案例檔案"}</strong>
                    <small>{info ? caseSourceName(info) + " · " + cases.length + " 筆案例" : "拖曳或選擇 .jsonl 檔案"}</small>
                  </span>
                </button>
              </div>
              <div className="source-actions">
                <button className="button" onClick={() => open("gitlab")}><GitFork size={15} />從 GitLab 匯入</button>
                <button className="button text-button" onClick={loadDemo}><FlaskConical size={15} />載入範例</button>
              </div>
            </section>

            <section className="setting-section">
              <h3><Globe2 size={16} />目標環境</h3>
              <div className="target-fields">
                {(["a", "b"] as const).map(side => <label className="target-field" key={side}>
                  <span><span className={"side-letter " + side}>{side.toUpperCase()}</span>{side === "a" ? "基準環境" : "對照環境"}</span>
                  <input className="mono" placeholder={side === "a" ? "https://api-a.example.com" : "https://api-b.example.com"}
                    value={targets[side]} onChange={event => setTargets(current => ({ ...current, [side]: event.target.value }))} />
                </label>)}
              </div>
            </section>

            <section className="setting-section">
              <div className="section-heading"><h3><LockKeyhole size={16} />Request Headers</h3><button className="icon-button" title="新增 Header" aria-label="新增 Header"
                onClick={() => setHeaders(current => [...current, { scope: "both", name: "", value: "" }])}><Plus size={18} /></button></div>
              {headers.length === 0 ? <p className="field-note">加入 Authorization 或其他請求 Header。</p> :
                <div className="header-list">{headers.map((row, index) => <div className="header-row" key={index}>
                  <select aria-label={"Header " + (index + 1) + " 範圍"} value={row.scope} onChange={event => updateHeader(index, { scope: event.target.value as HeadersRow["scope"] })}>
                    <option value="both">共用</option><option value="a">A</option><option value="b">B</option>
                  </select>
                  <input aria-label={"Header " + (index + 1) + " 名稱"} placeholder="Key" value={row.name}
                    onChange={event => updateHeader(index, { name: event.target.value })} />
                  <div className="header-value">
                    <input aria-label={"Header " + (index + 1) + " 值"} type={row.revealed ? "text" : "password"} autoComplete="off"
                      placeholder={row.needs_value ? "請補值" : "Value"} value={row.value} spellCheck={false}
                      onChange={event => updateHeader(index, { value: event.target.value, needs_value: false })} />
                    <button type="button" className="icon-button" title={row.revealed ? "隱藏 Header 值" : "顯示 Header 值"}
                      aria-label={(row.revealed ? "隱藏" : "顯示") + " Header " + (index + 1) + " 值"}
                      onClick={() => updateHeader(index, { revealed: !row.revealed })}>
                      {row.revealed ? <EyeOff size={15} /> : <Eye size={15} />}
                    </button>
                  </div>
                  <button className="icon-button" aria-label={"移除 Header " + (index + 1)}
                    onClick={() => setHeaders(current => current.filter((_, i) => index !== i))}><X size={15} /></button>
                </div>)}</div>}
            </section>

            <section className="setting-section">
              <h3><Braces size={16} />整批比對規則</h3>
              <button className="rule-picker" onClick={() => open("base")}>
                <div><strong>{modes[mode]?.title ?? mode}</strong><small>{modes[mode]?.description}</small></div><ChevronDown size={16} />
              </button>
              <p className="field-note override-count">{Object.keys(overrides).length} 筆案例有獨立規則</p>
            </section>

            {writeCases > 0 && <section className="setting-section">
              <label className="check-label"><input type="checkbox" checked={allowMutation} onChange={event => setAllowMutation(event.target.checked)} />允許可能改變資料的方法</label>
              <p className="field-note spaced">{writeCases} 筆請求可能改變 A、B 的資料。</p>
            </section>}
          </fieldset>
        </aside>

        <section className="results-area" aria-label="比對結果">
          <div className="results-card surface">
            <div className="results-heading">
              <div><h2>案例與結果</h2>
                <p>{working ? "正在比對 · " + results.length + " / " + cases.length
                  : snapshot ? (snapshot.completed ? "已完成 " : "已收到 ") + results.length + " / " + cases.length
                  : cases.length ? "已載入 " + cases.length + " 筆案例" : "匯入案例後即可檢視、執行與比對。"}</p></div>
              <button className="button" disabled={busy || !results.length} onClick={() => open("export-results")}><ArrowDownToLine size={15} />匯出結果</button>
            </div>
            {working && <progress className="run-progress" aria-label="比對進度" value={results.length} max={cases.length} />}
            {summary.spec_mismatches > 0 && <p className="spec-note"><CircleAlert size={15} />{summary.spec_mismatches} 筆案例的 A 或 B 狀態碼不符合預期。</p>}
            <div className="table-controls">
              <div className="tabs" aria-label="篩選比對結果">
                {([["all", "全部"], ...Object.entries(outcomeLabels)] as Array<[Filter, string]>).map(([key, title]) =>
                  <button key={key} className={filter === key ? "active" : ""} aria-pressed={filter === key}
                    onClick={() => setFilter(key)}>{title}<span className="tab-count">{key === "all" ? summary.total : summary[key]}</span></button>)}
              </div>
              {cases.length > 0 && <label className="search-field"><Search size={15} /><input placeholder="搜尋路徑、方法或 ID" aria-label="搜尋案例"
                value={search} onChange={event => setSearch(event.target.value)} /></label>}
            </div>
            {cases.length > 0 ? <>
              <div className="results-table-scroll">
                <table className="results-table"><thead><tr><th>請求</th><th>A</th><th>B</th><th>比對結果</th><th><span className="sr-only">詳細資料</span></th></tr></thead>
                  <tbody>{visible.map(item => {
                    const result = byId.get(item.case_id);
                    const overridden = Object.hasOwn(overrides, item.case_id);
                    return <tr key={item.case_id}>
                      <td><div className="request-cell"><span className={"method " + item.method.toLowerCase()}>{item.method}</span>
                        <button className="case-link" onClick={() => { setSelected(item); open("case"); }}><code>{item.path}</code><small>{item.case_id}</small></button>
                        {overridden && <span className="custom-rule" title="有獨立比對規則"><Settings2 size={13} /></span>}</div></td>
                      <td><span className={"http-status" + (result?.a.status_matches_spec === false ? " mismatch" : "")}>{result?.a.status ?? "—"}</span></td>
                      <td><span className={"http-status" + (result?.b.status_matches_spec === false ? " mismatch" : "")}>{result?.b.status ?? "—"}</span></td>
                      <td><Status result={result} /></td>
                      <td><button className="icon-button" aria-label={"開啟 " + item.case_id} onClick={() => { setSelected(item); open("case"); }}><ArrowRight size={16} /></button></td>
                    </tr>;
                  })}</tbody>
                </table>
                {!visible.length && <p className="no-results">沒有符合目前篩選條件的案例。</p>}
              </div>
              <footer className="table-footer">顯示 {visible.length} / {cases.length} 筆案例
                {summary.low_confidence > 0 && <span>{summary.low_confidence} 筆低信心</span>}
                {summary.suppressed_by_policy > 0 && <span>{summary.suppressed_by_policy} 筆套用規則後一致</span>}
              </footer>
            </> : <div className="empty-results">
              <div className="empty-symbol"><GitCompareArrows size={30} strokeWidth={1.6} /></div>
              <h3>尚未匯入案例</h3>
              <p>使用 skill 產生的 <code>cases.jsonl</code>，<br />或載入範例體驗 A/B 比對流程。</p>
              <button className="button" disabled={busy} onClick={loadDemo}><FlaskConical size={15} />載入範例<ArrowRight size={15} /></button>
            </div>}
          </div>
          <div className="workspace-footer"><Activity size={14} /> 由 japi 執行 HTTP 重播與回應比對</div>
        </section>
      </div>
    </main>

    <input ref={uploadInput} type="file" accept=".jsonl,.ndjson" hidden onChange={event => {
      void importCases(event.target.files?.[0]); event.target.value = "";
    }} />
    <input ref={presetInput} type="file" accept=".json,application/json" hidden onChange={event => {
      void importPreset(event.target.files?.[0]); event.target.value = "";
    }} />

    {modal === "gitlab" && <Modal title="從 GitLab 匯入" description="貼上案例檔案頁面或 Raw 的完整網址。" onClose={close}>
      <form className="form-stack" onSubmit={importGit}>
        <label className="field">GitLab 檔案網址
          <input className="mono" type="url" required placeholder="https://gitlab.com/team/project/-/blob/HEAD/cases.jsonl"
            value={git.fileUrl ?? ""} autoComplete="off" spellCheck={false}
            onChange={event => setGit(current => ({ ...current, fileUrl: event.target.value }))} />
        </label>
        <p className="field-note">網址中的版本會直接使用。若要跟隨專案的預設分支，可用 HEAD。</p>
        <label className="field">Personal Access Token（私人專案）
          <input className="mono" type="password" placeholder="具備 read_repository 或 read_api" value={git.token} autoComplete="off"
            onChange={event => setGit(current => ({ ...current, token: event.target.value }))} />
        </label>
        {dialogError && <p className="inline-error" role="alert">{dialogError}</p>}
        <div className="form-actions"><button className="button primary" disabled={loading}>{loading ? "匯入中…" : "匯入案例"}</button></div>
      </form>
    </Modal>}
    {modal === "base" && <Modal title="整批比對規則" description="案例預設繼承這裡的規則，可在單筆案例內覆寫。" onClose={close}>
      <RuleEditor initial={baseRule} onSave={rule => { setBaseRule(rule); close(); }} />
    </Modal>}
    {modal === "case" && selected && <Modal title={selected.method + " " + selected.path} description={selected.case_id} onClose={close} wide>
      {selected.blocked_reason && <p className="inline-error">案例已封鎖 · {selected.blocked_reason}</p>}
      {byId.has(selected.case_id) && snapshot && <>
        <p className="applied-rule field-note">本次比對 · {modes[comparisonMode(snapshot.overrides[selected.case_id]?.mode ?? snapshot.policy.mode)].title}
          {Object.hasOwn(snapshot.overrides, selected.case_id) ? " · 單筆規則" : " · 整批規則"}</p>
        <ResultDetail result={byId.get(selected.case_id)!} />
      </>}
      {!busy && <details className="case-rule" open={!byId.has(selected.case_id) || undefined}><summary><Settings2 size={17} />這筆案例的比對規則</summary>
        <RuleEditor initial={Object.hasOwn(overrides, selected.case_id) ? overrides[selected.case_id] : {}} inherited={mode} onSave={rule => {
          const updated = { ...overrides, [selected.case_id]: rule };
          if (!Object.keys(rule).length) delete updated[selected.case_id];
          setOverrides(updated);
          close();
        }} />
      </details>}
    </Modal>}
    {modal === "export" && <Modal title="匯出整包設定" description="將案例、A/B 環境、Request Headers 和比對規則存成可再匯入的 JSON。" onClose={close}>
      <div className="form-stack">
        <label className="check-label"><input type="checkbox" checked={includeValues} onChange={event => setIncludeValues(event.target.checked)} />包含 Header 的實際值（明文）</label>
        <p className="field-note">取消勾選可只保留 Header 名稱與 env: 參照，匯入後再補值。GitLab PAT 不會寫入設定檔。</p>
        <p className="field-note">設定檔內含原始案例內容。若案例本身帶有敏感資料，請妥善保管。</p>
        <div className="form-actions"><button className="button primary" onClick={exportPreset}><Code2 size={16} />下載 JSON</button></div>
      </div>
    </Modal>}
    {modal === "export-results" && <Modal title="匯出比對結果" description="勾選要下載的結果狀態，可複選。" onClose={close}>
      <ResultExport counts={summary} onExport={exportResults} />
    </Modal>}
  </>;
}
