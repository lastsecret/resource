import type { GitLabLocation } from "./gitlab";

export const modes = {
  custom: { title: "自訂規則", description: "自訂忽略欄位、排序、容差和其他條件。" },
  json_exact: { title: "JSON 精確比對", description: "比對 JSON 型別、值和陣列順序。" },
  raw_exact: { title: "原始內容比對", description: "逐位元組比對回應內容。" },
} as const;

export type Mode = keyof typeof modes;
export type Rule = { mode?: Mode | "semantic"; [key: string]: unknown };

export function comparisonMode(mode: Rule["mode"]): Mode {
  return mode === "json_exact" || mode === "raw_exact" ? mode : "custom";
}
export type HeadersRow = { scope: "both" | "a" | "b"; name: string; value: string; needs_value?: boolean };
export type CaseSource = {
  type: "file" | "gitlab" | "demo";
  name: string;
  gitlab?: GitLabLocation;
};
export type CaseInfo = {
  case_id: string;
  method: string;
  path: string;
  quality_confidence: string;
  blocked_reason?: string;
  expected_status?: number[] | null;
};
export type Outcome = "same" | "different" | "inconclusive";
export type Difference = { path: string; a?: unknown; b?: unknown; a_sha256?: string; b_sha256?: string; error?: string };
export type SideResponse = {
  status: number | null;
  status_matches_spec: boolean | null;
  headers: Record<string, string>;
  elapsed_ms: number | null;
  error: string | null;
  body: string | null;
  body_sha256: string | null;
  body_truncated: boolean | null;
  preview_truncated: boolean;
  response_size_captured: number | null;
};
export type CaseResult = CaseInfo & {
  outcome: Outcome;
  a: SideResponse;
  b: SideResponse;
  differences: Difference[];
  suppressed_by_policy?: boolean;
  quality_warnings?: Array<{ code: string; path?: string; message?: string }>;
};
export type Targets = { a: string; b: string };

export type Preset = {
  kind: "japi-workbench-preset";
  version: 1;
  source: { info: CaseSource; casesJsonl: string };
  targets: Targets;
  headers: HeadersRow[];
  baseRule: Rule;
  overrides: Record<string, Rule>;
};
export type RunSnapshot = {
  targets: Targets;
  policy: Rule;
  overrides: Record<string, Rule>;
  source: CaseSource;
  allowMutation: boolean;
  startedAt: string;
  completed: boolean;
};
type WorkbenchMessage =
  | { type: "cases"; cases: CaseInfo[] }
  | { type: "ready"; targets: Targets; policy: Rule; overrides: Record<string, Rule> }
  | { type: "result"; result: CaseResult }
  | { type: "done" }
  | { type: "error"; error: string };

export const baseDefault: Rule = { mode: "custom", array_order: "ignore" };
export const outcomeLabels = { same: "一致", different: "有差異", inconclusive: "無法判定" };
export const outcomes = Object.keys(outcomeLabels) as Outcome[];

export function summarizeResults(results: CaseResult[], total = results.length) {
  const summary = { total, same: 0, different: 0, inconclusive: 0, low_confidence: 0, suppressed_by_policy: 0, spec_mismatches: 0 };
  for (const result of results) {
    summary[result.outcome]++;
    if (result.quality_confidence === "low") summary.low_confidence++;
    if (result.suppressed_by_policy) summary.suppressed_by_policy++;
    if (result.a.status_matches_spec === false || result.b.status_matches_spec === false) summary.spec_mismatches++;
  }
  return summary;
}

export function resultsReport(snapshot: RunSnapshot, results: CaseResult[], selection: Outcome[], total: number) {
  const exported = results.filter(result => selection.includes(result.outcome));
  if (!exported.length) return null;
  const all = outcomes.every(outcome => selection.includes(outcome));
  const ids = new Set(exported.map(result => result.case_id));
  return {
    kind: "japi-workbench-results", version: 1, ...snapshot,
    overrides: all ? snapshot.overrides : Object.fromEntries(Object.entries(snapshot.overrides).filter(([id]) => ids.has(id))),
    exported_outcomes: selection,
    summary: { ...summarizeResults(exported, all ? total : exported.length), executed: exported.length },
    cases: exported,
  };
}

export const demoSource = [
  ["demo-health", "/api/health"],
  ["demo-products", "/api/products"],
  ["demo-product", "/api/products/101"],
  ["demo-categories", "/api/categories"],
  ["demo-inventory", "/api/inventory/101"],
].map(([case_id, path]) => JSON.stringify({
  case_id, endpoint_id: "GET " + path, request: { method: "GET", path }, expected_status: [200], quality_confidence: "high",
})).join("\n");

export function object(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function upgradeRule(rule: Rule): Rule {
  return rule.mode === "semantic" ? { ...rule, mode: "custom" } : rule;
}

export function presetOf(value: unknown): Preset {
  if (!object(value) || value.kind !== "japi-workbench-preset" || value.version !== 1) {
    throw new Error("請選取由工作台匯出的設定檔。");
  }
  const { source, targets, headers, baseRule, overrides } = value;
  if (!object(source) || typeof source.casesJsonl !== "string" || !object(source.info)
    || typeof source.info.name !== "string" || !["file", "gitlab", "demo"].includes(String(source.info.type))
    || !object(targets) || typeof targets.a !== "string" || typeof targets.b !== "string"
    || !Array.isArray(headers) || headers.some(row => !object(row) || typeof row.name !== "string"
      || typeof row.value !== "string" || !["both", "a", "b"].includes(String(row.scope)))
    || !object(baseRule) || !object(overrides) || Object.values(overrides).some(rule => !object(rule))) {
    throw new Error("設定檔缺少必要欄位或欄位格式錯誤。");
  }
  const gitlab = source.info.gitlab;
  if (gitlab !== undefined && (!object(gitlab)
    || ["instance", "project", "ref", "filePath"].some(key => typeof gitlab[key] !== "string"))) {
    throw new Error("設定檔的 GitLab 來源格式錯誤。");
  }
  const valid = value as Preset;
  const location = valid.source.info.gitlab;
  return {
    kind: valid.kind,
    version: valid.version,
    source: {
      info: {
        type: valid.source.info.type,
        name: valid.source.info.name,
        ...(location && { gitlab: {
          instance: location.instance, project: location.project, ref: location.ref, filePath: location.filePath,
        } }),
      },
      casesJsonl: valid.source.casesJsonl,
    },
    targets: { a: valid.targets.a, b: valid.targets.b },
    headers: valid.headers.map(({ scope, name, value, needs_value }) => ({
      scope, name, value, ...(needs_value === true && { needs_value: true }),
    })),
    baseRule: upgradeRule(valid.baseRule),
    overrides: Object.fromEntries(Object.entries(valid.overrides).map(([id, rule]) => [id, upgradeRule(rule)])),
  };
}

export async function post(input: object, signal?: AbortSignal) {
  const response = await fetch("/api/workbench", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(input),
    signal,
  });
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    throw new Error(data.error || "工作台回傳 HTTP " + response.status);
  }
  return response;
}

export async function readEvents(response: Response, onMessage: (message: WorkbenchMessage) => void) {
  if (!response.body) throw new Error("工作台未回傳資料。");
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let pending = "";
  function deliver(line: string) {
    if (!line.trim()) return;
    const message: WorkbenchMessage = JSON.parse(line);
    if (message.type === "error") throw new Error(message.error);
    onMessage(message);
  }
  try {
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      pending += decoder.decode(value, { stream: true });
      let newline = pending.indexOf("\n");
      while (newline >= 0) {
        deliver(pending.slice(0, newline));
        pending = pending.slice(newline + 1);
        newline = pending.indexOf("\n");
      }
    }
    deliver(pending + decoder.decode());
  } finally {
    await reader.cancel().catch(() => {});
  }
}

export async function inspect(source: string) {
  let cases: CaseInfo[] = [];
  await readEvents(await post({ action: "inspect", source }), event => {
    if (event.type === "cases") cases = event.cases;
  });
  if (!cases.length) throw new Error("找不到可匯入的案例。");
  return cases;
}

export function download(name: string, value: object) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(value, null, 2) + "\n"], { type: "application/json" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

