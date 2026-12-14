import { Plus, X } from "lucide-react";
import { useState, type FormEvent } from "react";
import { comparisonMode, modes, object, type Mode, type Rule } from "../lib/workbench";

type Choice = readonly [string | boolean, string];
type RuleField = {
  key: string;
  label: string;
  initial: string;
} & (
  | { kind: "select"; choices: readonly Choice[] }
  | { kind: "list"; placeholder: string }
  | { kind: "number" }
);
type Draft = Record<string, string>;
type PathDraft = { path: string; fields: Draft };

const headersField: RuleField = {
  kind: "list", key: "headers_include", label: "比對回應 Headers",
  initial: "content-type", placeholder: "每行一個名稱，例如 content-type",
};
const ignoredPaths: RuleField = {
  kind: "list", key: "ignore_paths", label: "忽略 JSON 欄位",
  initial: "", placeholder: "每行一個 JSONPath，例如 $.updatedAt",
};
const customFields: RuleField[] = [
  { kind: "select", key: "string_case_sensitive", label: "字串大小寫", initial: "false", choices: [[false, "忽略大小寫"], [true, "區分大小寫"]] },
  { kind: "select", key: "array_order", label: "陣列順序", initial: "ignore", choices: [["ignore", "忽略順序"], ["preserve", "保留順序"]] },
  { kind: "number", key: "numeric_tolerance", label: "數值容差", initial: "0.01" },
  { kind: "select", key: "strict_numeric_type", label: "數值型別", initial: "false", choices: [[false, "整數與小數可視為相等"], [true, "嚴格比對整數與小數"]] },
  { kind: "select", key: "trim_string", label: "字串首尾空白", initial: "true", choices: [[true, "去除首尾空白"], [false, "保留首尾空白"]] },
  { kind: "select", key: "unicode_normalization", label: "Unicode 正規化", initial: "NFC", choices: [["none", "關閉"], ["NFC", "NFC"], ["NFD", "NFD"], ["NFKC", "NFKC"], ["NFKD", "NFKD"]] },
  { kind: "select", key: "null_missing_equal", label: "Null 與缺少欄位", initial: "true", choices: [[true, "視為相等"], [false, "視為不同"]] },
  { kind: "select", key: "null_empty_array_equal", label: "Null 與空陣列", initial: "true", choices: [[true, "視為相等"], [false, "視為不同"]] },
];

function draftFrom(rule: Rule, fields: RuleField[]): Draft {
  return Object.fromEntries(fields.flatMap(({ key }) => {
    const value = rule[key];
    if (Array.isArray(value)) return [[key, value.join("\n")]];
    if (["string", "boolean", "number"].includes(typeof value)) return [[key, String(value)]];
    return [];
  }));
}

function valuesFrom(draft: Draft, fields: RuleField[]): Rule {
  const rule: Rule = {};
  for (const field of fields) {
    if (!Object.hasOwn(draft, field.key)) continue;
    const value = draft[field.key];
    if (field.kind === "list") {
      const items = value.split(field.key === "headers_include" ? /[\n,]/ : /\n/).map(item => item.trim()).filter(Boolean);
      if (field.key === "ignore_paths" && items.some(item => !item.startsWith("$"))) {
        throw new Error("忽略欄位的 JSONPath 需以 $ 開頭。");
      }
      rule[field.key] = items;
    } else if (field.kind === "number") {
      const number = Number(value);
      if (!value.trim() || !Number.isFinite(number) || number < 0) throw new Error("數值容差須為大於或等於 0 的數字。");
      rule[field.key] = number;
    } else {
      const choice = field.choices.find(([key]) => String(key) === value);
      if (!choice) throw new Error("請選擇有效的「" + field.label + "」設定。");
      rule[field.key] = choice[0];
    }
  }
  return rule;
}

function FieldOptions({ fields, draft, onChange, extra }: {
  fields: RuleField[];
  draft: Draft;
  onChange: (next: Draft) => void;
  extra?: React.ReactNode;
}) {
  return <div className="rule-options">{fields.map(field => {
    const selected = Object.hasOwn(draft, field.key);
    const update = (value: string) => onChange({ ...draft, [field.key]: value });
    return <div key={field.key} className={"rule-option" + (selected ? " selected" : "") + (field.kind === "list" ? " span-options" : "")}>
      <label className="check-label">
        <input type="checkbox" checked={selected} onChange={event => {
          const next = { ...draft };
          if (event.target.checked) next[field.key] = field.initial;
          else delete next[field.key];
          onChange(next);
        }} />
        {field.label}
      </label>
      {selected && (field.kind === "list"
        ? <textarea rows={2} className="code-input" aria-label={field.label + "設定"} placeholder={field.placeholder} value={draft[field.key]} onChange={event => update(event.target.value)} />
        : field.kind === "number"
          ? <input type="number" min={0} step="any" required aria-label={field.label + "設定"} value={draft[field.key]} onChange={event => update(event.target.value)} />
          : <select aria-label={field.label + "設定"} value={draft[field.key]} onChange={event => update(event.target.value)}>
            {field.choices.map(([key, title]) => <option key={String(key)} value={String(key)}>{title}</option>)}
          </select>)}
    </div>;
  })}{extra}</div>;
}

export function RuleEditor({ initial, inherited, onSave }: {
  initial: Rule;
  inherited?: Mode;
  onSave: (rule: Rule) => void;
}) {
  const initialMode = inherited && initial.mode === undefined ? "" : comparisonMode(initial.mode);
  const [selected, select] = useState<Mode | "">(initialMode);
  const [draft, setDraft] = useState(() => draftFrom(initial, [headersField, ignoredPaths, ...customFields]));
  const [pathsEnabled, setPathsEnabled] = useState(Array.isArray(initial.path_rules));
  const [paths, setPaths] = useState<PathDraft[]>(() => (
    Array.isArray(initial.path_rules)
      ? initial.path_rules.filter(object).map(rule => ({ path: String(rule.path ?? ""), fields: draftFrom(rule, customFields) }))
      : []
  ));
  const [error, setError] = useState("");
  const active = selected || inherited || "custom";
  const custom = active === "custom";
  const fields = custom ? [headersField, ignoredPaths, ...customFields] : [headersField];

  function updatePath(index: number, patch: Partial<PathDraft>) {
    setPaths(current => current.map((entry, i) => i === index ? { ...entry, ...patch } : entry));
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    try {
      const rule = valuesFrom(draft, fields);
      if (selected) rule.mode = selected;
      if (custom && pathsEnabled) rule.path_rules = paths.map(entry => {
        const path = entry.path.trim();
        if (!path.startsWith("$")) throw new Error("局部規則的 JSONPath 需以 $ 開頭。");
        return { path, ...valuesFrom(entry.fields, customFields) };
      });
      onSave(rule);
    } catch (error) {
      setError(error instanceof Error ? error.message : "無法儲存規則。");
    }
  }

  return <form className="form-stack" onSubmit={submit}>
    <label className="field">比對模式
      <select value={selected} onChange={event => {
        const mode = event.target.value as Mode | "";
        if (!inherited && mode === "custom" && !Object.hasOwn(draft, "array_order")) {
          setDraft({ ...draft, array_order: "ignore" });
        }
        select(mode);
      }}>
        {inherited && <option value="">繼承整批模式 · {modes[inherited]?.title}</option>}
        {Object.entries(modes).map(([key, value]) => <option key={key} value={key}>{value.title}</option>)}
      </select>
    </label>
    <p className="field-note">{modes[active]?.description}</p>
    <fieldset className="rule-fields">
      <legend>{inherited ? "選擇這筆案例要覆寫的項目" : "選擇要套用的比對項目"}</legend>
      <FieldOptions fields={fields} draft={draft} onChange={setDraft} extra={custom && <div className={"rule-option span-options" + (pathsEnabled ? " selected" : "")}>
        <label className="check-label">
          <input type="checkbox" checked={pathsEnabled} onChange={event => setPathsEnabled(event.target.checked)} />指定 JSONPath 的局部規則
        </label>
        {pathsEnabled && <div className="path-rules">
          {paths.map((entry, index) => <div className="path-rule" key={index}>
            <div className="path-rule-heading">
              <label className="field">JSONPath
                <input className="mono" required placeholder="$.items[*].name" value={entry.path} onChange={event => updatePath(index, { path: event.target.value })} />
              </label>
              <button type="button" className="icon-button" aria-label={"移除局部規則 " + (index + 1)}
                onClick={() => setPaths(current => current.filter((_, i) => i !== index))}><X size={15} /></button>
            </div>
            <FieldOptions fields={customFields} draft={entry.fields} onChange={fields => updatePath(index, { fields })} />
          </div>)}
          <button type="button" className="button small" onClick={() => setPaths(current => [...current, { path: "", fields: {} }])}><Plus size={14} />新增局部規則</button>
        </div>}
      </div>} />
    </fieldset>
    {error && <p className="inline-error" role="alert">{error}</p>}
    <div className="form-actions">
      {inherited && <button type="button" className="button" onClick={() => onSave({})}>還原整批規則</button>}
      <button className="button primary">儲存規則</button>
    </div>
  </form>;
}
