/// <reference path="./style.d.ts" />
import React, {
  useState as S,
  useEffect as E,
  useRef as R,
  useMemo as M,
} from "react";
import { createRoot } from "react-dom/client";
import {
  Activity,
  Layers,
  Play,
  Square,
  History,
  Search,
  Download,
  Upload,
  X,
  Copy,
  ChevronRight,
  ChevronLeft,
  RefreshCw,
  Radio,
  Logs,
  ChartNoAxesGantt,
  Trash2,
  ZoomIn,
  ZoomOut,
  RotateCcw,
  PanelLeft,
  Focus,
  ArrowDownToLine,
  Pause,
} from "lucide-react";
import { scaleLinear } from "d3-scale";
import { useVirtualizer } from "@tanstack/react-virtual";
import "./style.css";
type Src = {
  key: string;
  app: string;
  pod: string;
  container: string;
  phase: string;
  count: number;
  status: string;
  error?: string;
  first?: number;
  last?: number;
};
type Job = {
  id: string;
  state: string;
  ns: string;
  context: string;
  count: number;
  created: number;
  live?: boolean;
  sources: Src[];
  error?: string;
};
type Row = {
  id: number;
  t: number;
  src: number;
  tr: string;
  lvl: string;
  msg: string;
  raw: string;
};
type Point = [number, number, number, string, string];
const enc = (obj: any) => new URLSearchParams(obj).toString(),
  date = (t: number) => new Date(t).toLocaleDateString("sv-SE"),
  clock = (t: number) =>
    new Date(t).toTimeString().slice(0, 8) +
    "." +
    String(t % 1000).padStart(3, "0"),
  local = (t: number) => date(t) + "T" + clock(t).slice(0, 8);
const colors: Record<string, string> = {
  ERROR: "#dc4051",
  FATAL: "#dc4051",
  INFO: "#078b85",
  WARN: "#e59719",
  TRACE: "#8091a5",
  DEBUG: "#8057cf",
};
const color = (l: string) => colors[l] || "#758399";
async function api(url: string, body?: any, method?: string) {
  const r = await fetch("/api/" + url, {
    method: method || (body ? "POST" : "GET"),
    body: body instanceof File ? body : JSON.stringify(body),
    headers: body instanceof File ? {} : { "Content-Type": "application/json" },
  });
  const v = await r.json();
  if (!r.ok)
    throw Error(
      typeof v.detail === "string" ? v.detail : JSON.stringify(v.detail),
    );
  return v;
}
function Timeline({
  points: p,
  job,
  chosen,
  pick,
  total,
}: {
  points: Point[];
  job: Job;
  chosen: number;
  pick: (id: number) => void;
  total: number;
}) {
  const [group, G] = S<"app" | "pod" | "key">("app"),
    [range, Z] = S<number[] | null>(null),
    [solo, F] = S(""),
    [hover, H] = S(0);
  const box = R<HTMLDivElement>(null),
    [width, W] = S(800),
    drag = R<any>(null),
    [rect, B] = S<number[]>([]);
  E(() => {
    let obs = new ResizeObserver(([e]) =>
      W(Math.max(640, e.contentRect.width)),
    );
    obs.observe(box.current!);
    return () => obs.disconnect();
  }, []);
  const label = (a: Point) => job.sources[a[2]][group];
  const lanes = Array.from(new Set(p.map(label))).filter(
    (l) => !solo || l === solo,
  );
  const lo = p[0]?.[1] || 0,
    hi = Math.max(lo + 1, p.at(-1)?.[1] || 0);
  const [a, b] = range || [lo, hi],
    left = group === "app" ? 155 : 238,
    right = width - 58;
  const x = scaleLinear().domain([a, b]).range([left, right]);
  const select = p.findIndex((v) => v[0] === chosen),
    pt = p.find((v) => v[0] === hover) || p[select];
  function zoom(k: number, m = (a + b) / 2) {
    let len = Math.min(hi - lo, Math.max(1, (b - a) * k)),
      start = Math.max(lo, Math.min(hi - len, m - ((m - a) * len) / (b - a)));
    Z(len >= hi - lo ? null : [start, start + len]);
  }
  const clusters = new Map<string, Point[]>();
  for (let v of p) {
    if (v[1] < a || v[1] > b || (solo && label(v) !== solo)) continue;
    let key = label(v) + "|" + Math.round(x(v[1]) / 11);
    if (!clusters.has(key)) clusters.set(key, []);
    clusters.get(key)!.push(v);
  }
  E(() => {
    if (select >= 0) {
      if (p[select][1] < a || p[select][1] > b) Z(null);
      if (solo && label(p[select]) !== solo) F("");
    }
  }, [chosen]);
  const pos = (e: any) =>
    e.clientX - e.currentTarget.getBoundingClientRect().left;
  return (
    <div className="timeline">
      <div className="tools">
        <b>服務時間軸</b>
        <select
          value={group}
          onChange={(e) => {
            G(e.target.value as any);
            F("");
          }}
        >
          <option value="app">Application</option>
          <option value="pod">Pod</option>
          <option value="key">Container</option>
        </select>
        <span>
          {total.toLocaleString()} 筆{" "}
          {total > 50000 ? "（圖顯示前 50,000 筆）" : ""}
        </span>
        <i />
        <button
          title="上一筆"
          disabled={select <= 0}
          onClick={() => {
            Z(null);
            F("");
            pick(p[select - 1][0]);
          }}
        >
          <ChevronLeft />
        </button>
        <button
          title="下一筆"
          disabled={select >= p.length - 1}
          onClick={() => {
            Z(null);
            F("");
            pick(p[select + 1][0]);
          }}
        >
          <ChevronRight />
        </button>
        <button onClick={() => zoom(0.5)}>
          <ZoomIn />
        </button>
        <button onClick={() => zoom(2)}>
          <ZoomOut />
        </button>
        <button
          onClick={() => {
            Z(null);
            F("");
          }}
        >
          <RotateCcw />
        </button>
      </div>
      <div
        ref={box}
        className="svgbox"
        onWheel={(e) => {
          let v = e.clientX - e.currentTarget.getBoundingClientRect().left;
          if (v >= left) zoom(e.deltaY > 0 ? 1.4 : 0.7, x.invert(v));
        }}
      >
        <svg
          width={width}
          height={lanes.length * 52 + 39}
          style={{ touchAction: "none" }}
          onPointerDown={(e) => {
            if (pos(e) < left) return;
            drag.current = [pos(e), a, b, e.shiftKey];
            e.currentTarget.setPointerCapture(e.pointerId);
          }}
          onPointerMove={(e) => {
            if (!drag.current) return;
            let [s, u, v, shift] = drag.current;
            if (shift) B([s, pos(e)]);
            else {
              let n = Math.max(
                lo,
                Math.min(
                  hi - v + u,
                  u + ((s - pos(e)) * (v - u)) / (right - left),
                ),
              );
              Z([n, n + v - u]);
            }
          }}
          onPointerUp={() => {
            if (rect.length && Math.abs(rect[0] - rect[1]) > 4)
              Z(
                rect
                  .map((t) => x.invert(Math.max(left, Math.min(right, t))))
                  .sort((u, v) => u - v),
              );
            B([]);
            drag.current = null;
          }}
        >
          {lanes.map((l, i) => (
            <g key={l} onClick={() => F(solo ? "" : l)}>
              <rect
                x={left - 10}
                y={i * 52}
                height={49}
                width={right - left + 22}
                rx={4}
                fill="#f0f5f8"
              />
              <text x={10} y={i * 52 + 29} style={{ cursor: "pointer" }}>
                <title>{l}</title>
                {l.length > left / 8
                  ? l.slice(0, Math.floor(left / 8) - 6) + "…" + l.slice(-4)
                  : l}
              </text>
            </g>
          ))}
          {Array.from(
            { length: Math.max(2, Math.floor((right - left) / 125) + 1) },
            (_, i) =>
              a + (i * (b - a)) / Math.max(1, Math.floor((right - left) / 125)),
          ).map((v, i) => (
            <g key={i}>
              <line
                x1={x(v)}
                x2={x(v)}
                y2={52 * lanes.length}
                stroke="#d9e3eb"
              />
              <text x={x(v)} y={52 * lanes.length + 20} textAnchor="middle">
                {clock(Math.round(v))}
              </text>
            </g>
          ))}
          {pt && (
            <line
              x1={x(pt[1])}
              x2={x(pt[1])}
              y2={52 * lanes.length}
              stroke={color(pt[3])}
              strokeDasharray="4 3"
            />
          )}
          {[...clusters.values()].map((list) => {
            let v =
                list.find((r) => r[0] === chosen) ||
                list.find((r) => r[3] === "ERROR") ||
                list[0],
              y = lanes.indexOf(label(v)) * 52 + 25;
            return (
              <g
                key={v[0]}
                transform={"translate(" + x(v[1]) + "," + y + ")"}
                style={{ cursor: "pointer" }}
                onPointerDown={(e) => e.stopPropagation()}
                onMouseEnter={() => H(v[0])}
                onMouseLeave={() => H(0)}
                onClick={() =>
                  pick(
                    list[
                      (list.findIndex((r) => r[0] === chosen) + 1) % list.length
                    ][0],
                  )
                }
              >
                <title>
                  {label(v) +
                    " · " +
                    clock(v[1]) +
                    " · " +
                    v[3] +
                    " · " +
                    v[4] +
                    (list.length > 1
                      ? " · 點擊輪看 " + list.length + " 筆"
                      : "")}
                </title>
                {v[0] === chosen && (
                  <circle r={14} fill="none" stroke={color(v[3])} />
                )}
                <circle
                  r={list.length > 1 ? 10 : 6}
                  fill={color(v[3])}
                  stroke="white"
                />
                {list.length > 1 && (
                  <text
                    textAnchor="middle"
                    y={3}
                    style={{ fill: "white", fontSize: 10 }}
                  >
                    {list.length}
                  </text>
                )}
              </g>
            );
          })}
          {rect.length > 0 && (
            <rect
              x={Math.min(...rect)}
              width={Math.abs(rect[1] - rect[0])}
              height="100%"
              fill="#12978e30"
            />
          )}
        </svg>
      </div>
      <div className="hint">
        {pt
          ? clock(pt[1]) +
            " · " +
            label(pt) +
            " · " +
            pt[3] +
            "　距起點 " +
            (pt[1] - lo) +
            " ms" +
            (select > 0 && (!hover || hover === chosen)
              ? "　距上一筆 " + (pt[1] - p[select - 1][1]) + " ms"
              : "") +
            (hover ? "　" + pt[4] : "")
          : "滾輪縮放　拖曳平移　Shift + 拖曳框選　點選服務聚焦"}
      </div>
    </div>
  );
}
function App() {
  const [ctx, C] = S(""),
    [contexts, CS] = S<string[]>([]),
    [ns, N] = S(""),
    [names, NS] = S<string[]>([]),
    [pods, P] = S<Src[]>([]),
    [keys, K] = S<string[]>([]),
    [refresh, U] = S(0),
    [demo, D] = S(false);
  const [mode, Md] = S("recent"),
    [min, Mi] = S(10),
    [dur, Du] = S(5),
    [from, Fr] = S(local(Date.now() - 600000)),
    [to, To] = S(local(Date.now()));
  const [job, J] = S<Job | null>(null),
    [hist, Hist] = S<Job[]>([]),
    [tab, T] = S(0),
    [error, Err] = S(""),
    [busy, Busy] = S(false),
    [side, Side] = S(true),
    [show, Show] = S(false);
  const [q, Q] = S(""),
    [tr, Tr] = S(""),
    [lvl, L] = S(""),
    [page, Page] = S(0),
    [result, Res] = S<{ rows: Row[]; page: number; total: number }>({
      rows: [],
      page: 0,
      total: 0,
    }),
    [points, Points] = S<Point[]>([]),
    [chosen, A] = S(0),
    [detail, V] = S<Row | null>(null),
    [filter, Filter] = S(""),
    [follow, Follow] = S(false),
    [saved, Save] = S<any>(null);
  const k = job?.id,
    live = job?.state === "擷取中",
    scroll = R<HTMLDivElement>(null),
    file = R<HTMLInputElement>(null);
  const fail = (e: any) => Err(e.message);
  E(() => {
    api("contexts")
      .then((r) => {
        CS(r.names);
        C(r.current || r.names[0] || "");
        D(r.demo);
      })
      .catch(fail);
  }, []);
  E(() => {
    let active = true;
    N("");
    NS([]);
    if (ctx)
      api("namespaces?" + enc({ context: ctx }))
        .then((v) => {
          if (active) {
            NS(v);
            N(v[0] || "");
          }
        })
        .catch((e) => active && fail(e));
    return () => {
      active = false;
    };
  }, [ctx]);
  E(() => {
    let active = true;
    P([]);
    K([]);
    if (ctx && ns) {
      let id = setTimeout(
        () =>
          api("pods?" + enc({ context: ctx, ns }))
            .then((v) => {
              if (active) {
                P(v);
                if (demo) K(v.map((s: Src) => s.key));
              }
            })
            .catch((e) => active && fail(e)),
        250,
      );
      return () => {
        clearTimeout(id);
        active = false;
      };
    }
  }, [ctx, ns, refresh, demo]);
  E(() => {
    if (tab === 2) api("history").then(Hist).catch(fail);
  }, [tab, k]);
  E(() => {
    if (!k || !live) return;
    const es = new EventSource("/api/" + k + "/stream");
    es.onmessage = (e) => {
      const m = JSON.parse(e.data);
      J(m);
      if (m.state !== "擷取中") {
        es.close();
        if (m.sources.some((s: Src) => s.error)) Show(true);
      }
    };
    return () => es.close();
  }, [k, live]);
  const params = enc({ q, tr, lvl });
  E(() => {
    Points([]);
  }, [params, k]);
  function reset() {
    scroll.current?.scrollTo(0, 0);
    Page(0);
    V(null);
    A(0);
    Follow(false);
  }
  function open(m: Job) {
    J(m);
    Q("");
    Tr("");
    L("");
    T(0);
    reset();
    Show(false);
    Save(null);
    Err("");
    Res({ rows: [], page: 0, total: 0 });
    Follow(!!m.live && m.state === "擷取中");
  }
  function trace(id: string) {
    if (!id) return;
    Points([]);
    if (tab === 0) Save({ q, tr, lvl, page: result.page });
    Q("");
    L("");
    Tr(id);
    T(1);
    reset();
  }
  function back() {
    if (tab === 0) return;
    if (saved) {
      Q(saved.q);
      Tr(saved.tr);
      L(saved.lvl);
      Page(saved.page);
      Save(null);
    }
    T(0);
    V(null);
    A(0);
  }
  async function start() {
    Busy(true);
    Err("");
    try {
      open(
        await api("start", {
          context: ctx,
          ns,
          keys,
          minutes: min,
          duration: dur,
          live: mode === "live",
          ...(mode === "range"
            ? {
                start: new Date(from).toISOString(),
                end: new Date(to).toISOString(),
              }
            : {}),
        }),
      );
    } catch (e) {
      fail(e);
    } finally {
      Busy(false);
    }
  }
  const virt = useVirtualizer({
    count: result.rows.length,
    getScrollElement: () => scroll.current,
    estimateSize: () => 41,
    overscan: 10,
  });
  const latestCount = R(0);
  latestCount.current = job?.count || 0;
  E(() => {
    if (!k || tab === 2) return;
    let active = true;
    let seen = -1;
    async function refreshRows() {
      if (!active) return;
      const next = latestCount.current;
      if (next === seen) {
        id = setTimeout(refreshRows, 300);
        return;
      }
      seen = next;
      try {
        let url = k + "/logs?" + params;
        let r = await api(
          url + "&page=" + (follow ? -1 : page) + "&focus=" + chosen,
        );
        if (!active) return;
        Res(r);
        if (tab === 1 && tr) {
          let x = await api(url + "&chart=true");
          if (active) Points(x.points);
        } else Points([]);
      } catch (e) {
        if (active) fail(e);
      }
      if (live && active) id = setTimeout(refreshRows, 300);
    }
    let id = setTimeout(refreshRows, 80);
    return () => {
      clearTimeout(id);
      active = false;
    };
  }, [k, params, tab, page, live, chosen, follow]);
  E(() => {
    if (!k || !chosen) {
      V(null);
      return;
    }
    let active = true;
    api(k + "/detail/" + chosen)
      .then((v) => {
        if (active) V(v);
      })
      .catch(fail);
    return () => {
      active = false;
    };
  }, [k, chosen]);
  E(() => {
    let i = result.rows.findIndex((r) => r.id === chosen);
    if ((follow && result.rows.length) || i >= 0)
      requestAnimationFrame(() =>
        virt.scrollToIndex(follow ? result.rows.length - 1 : i, {
          align: follow ? "end" : "center",
        }),
      );
  }, [result]);
  function pick(i: number) {
    Follow(false);
    A(i);
  }
  const groups = Array.from(new Set(pods.map((v) => v.app)));
  const toggle = (list: string[], on: boolean) =>
    K(
      on
        ? [...new Set([...keys, ...list])]
        : keys.filter((v) => !list.includes(v)),
    );
  const src = detail && job?.sources[detail.src];
  const nav = ["Log Explorer", "Trace Timeline", "History"];
  return (
    <>
      <header>
        <div className="brand">
          <Activity />
          Logscope
        </div>
        <button onClick={() => Side(!side)} title="切換側欄">
          <PanelLeft />
        </button>
        {nav.map((n, i) => (
          <button
            key={n}
            className={tab === i ? "active" : ""}
            onClick={() =>
              i === 0 ? back() : i === 1 && tr ? trace(tr) : T(i)
            }
          >
            {i === 0 ? <Logs /> : i === 1 ? <ChartNoAxesGantt /> : <History />}
            {n}
          </button>
        ))}
        <i />
        {demo && <strong>DEMO</strong>}
        <small>●　LOCAL</small>
      </header>
      <main>
        {side && (
          <aside>
            <div className="section">
              <b>
                <Layers /> 擷取來源
              </b>
              <i />
              <button onClick={() => U(refresh + 1)} title="重新整理">
                <RefreshCw />
              </button>
            </div>
            <label>Context</label>
            <select value={ctx} onChange={(e) => C(e.target.value)}>
              {contexts.map((n) => (
                <option key={n}>{n}</option>
              ))}
            </select>
            <label>Namespace</label>
            {names.length ? (
              <select value={ns} onChange={(e) => N(e.target.value)}>
                {names.map((n) => (
                  <option key={n}>{n}</option>
                ))}
              </select>
            ) : (
              <input
                placeholder="手動輸入 Namespace"
                value={ns}
                onChange={(e) => N(e.target.value)}
              />
            )}
            <div className="section">
              <label>
                Containers · {keys.length}/{pods.length}
              </label>
              <i />
              <button
                onClick={() =>
                  K(keys.length === pods.length ? [] : pods.map((v) => v.key))
                }
              >
                {keys.length === pods.length ? "清除" : "全選"}
              </button>
            </div>
            <input
              value={filter}
              placeholder="搜尋服務、Pod、Container"
              onChange={(e) => Filter(e.target.value)}
            />
            <div className="tree">
              {groups.map((g) => {
                const list = pods.filter(
                  (s) =>
                    s.app === g &&
                    (g + s.key).toLowerCase().includes(filter.toLowerCase()),
                );
                return list.length ? (
                  <details key={g} open={groups.length <= 5}>
                    <summary>
                      <input
                        type="checkbox"
                        checked={list.every((s) => keys.includes(s.key))}
                        onChange={(e) =>
                          toggle(
                            list.map((v) => v.key),
                            e.target.checked,
                          )
                        }
                      />
                      {g} <small>{list.length}</small>
                    </summary>
                    {list.map((s) => (
                      <label key={s.key} title={s.key + " · " + s.phase}>
                        <input
                          type="checkbox"
                          checked={keys.includes(s.key)}
                          onChange={(e) => toggle([s.key], e.target.checked)}
                        />
                        <span>{s.pod}</span> / {s.container}
                      </label>
                    ))}
                  </details>
                ) : null;
              })}
              {!pods.length && <p>尚無來源</p>}
            </div>
            <label>擷取方式</label>
            <div className="mode">
              {["recent", "range", "live"].map((n, i) => (
                <button
                  key={n}
                  className={mode === n ? "on" : ""}
                  onClick={() => Md(n)}
                >
                  {["最近", "指定區間", "持續"][i]}
                </button>
              ))}
            </div>
            {mode === "range" ? (
              <>
                <input
                  type="datetime-local"
                  step={1}
                  value={from}
                  onChange={(e) => Fr(e.target.value)}
                />
                <input
                  type="datetime-local"
                  step={1}
                  value={to}
                  onChange={(e) => To(e.target.value)}
                />
              </>
            ) : (
              <>
                <label>回溯分鐘</label>
                <input
                  type="number"
                  min={0}
                  value={min}
                  onChange={(e) => Mi(+e.target.value)}
                />
                {mode === "live" && (
                  <>
                    <label>持續分鐘（0 為手動停止）</label>
                    <input
                      type="number"
                      min={0}
                      value={dur}
                      onChange={(e) => Du(+e.target.value)}
                    />
                  </>
                )}
              </>
            )}
            {live ? (
              <button
                className="stop"
                onClick={() => api(k + "/stop", {}).catch(fail)}
              >
                <Square />
                停止擷取
              </button>
            ) : (
              <button
                className="primary"
                disabled={busy || !keys.length}
                onClick={start}
              >
                <Play />
                開始擷取
              </button>
            )}
          </aside>
        )}
        <article>
          {error && (
            <div className="error">
              {error}
              <button onClick={() => Err("")}>
                <X />
              </button>
            </div>
          )}
          {tab === 2 ? (
            <div className="history">
              <div className="tools">
                <h2>擷取紀錄</h2>
                <i />
                <input
                  hidden
                  type="file"
                  accept=".zip"
                  ref={file}
                  onChange={async (e) => {
                    const f = e.target.files?.[0];
                    if (f) {
                      e.target.value = "";
                      try {
                        open(await api("import", f));
                      } catch (err) {
                        fail(err);
                      }
                    }
                  }}
                />
                <button onClick={() => file.current?.click()}>
                  <Upload />
                  匯入 ZIP
                </button>
              </div>
              {hist.map((m) => (
                <div key={m.id} className="record">
                  <button onClick={() => open(m)}>
                    {date(m.created)}　{clock(m.created)}　{m.context} / {m.ns}
                  </button>
                  <i />
                  {m.count} 筆 · {m.state}
                  <a href={"/api/" + m.id + "/export"}>
                    <Download />
                  </a>
                  <button
                    disabled={m.state === "擷取中"}
                    onClick={async () => {
                      if (confirm("永久刪除此筆本機擷取紀錄？"))
                        try {
                          await api(m.id, undefined, "DELETE");
                          Hist(hist.filter((x) => x.id !== m.id));
                          if (k === m.id) {
                            J(null);
                            reset();
                          }
                        } catch (e) {
                          fail(e);
                        }
                    }}
                  >
                    <Trash2 />
                  </button>
                </div>
              ))}
              {!hist.length && <p>尚無擷取紀錄</p>}
            </div>
          ) : (
            <>
              <div className="tools top">
                <h2>{tab ? "Trace 時間軸" : "日誌檢視"}</h2>
                {job && (
                  <>
                    <span>
                      {job.context} / {job.ns}
                    </span>
                    <button onClick={() => Show(!show)}>
                      <Radio />
                      {job.state} · {job.sources.length} 個來源
                    </button>
                  </>
                )}
                <i />
                {job && (
                  <>
                    <a href={"/api/" + k + "/export"}>
                      <Download />
                      全部 ZIP
                    </a>
                    <a href={"/api/" + k + "/export?" + params}>
                      <Download />
                      篩選 ZIP
                    </a>
                  </>
                )}
              </div>
              {show && job && (
                <div className="sources">
                  {job.error}
                  {job.sources.map((s) => (
                    <div key={s.key}>
                      {s.key}　{s.status}　{s.count} 筆　
                      {s.first && clock(s.first) + " → " + clock(s.last!)}　
                      {s.error}
                    </div>
                  ))}
                </div>
              )}
              <div className="tools bar">
                <div className="search">
                  <Search />
                  <input
                    value={q}
                    placeholder="搜尋原始 Log…"
                    onChange={(e) => {
                      Q(e.target.value);
                      reset();
                    }}
                  />
                </div>
                <input
                  className="trace"
                  value={tr}
                  placeholder="Trace ID"
                  onChange={(e) => {
                    Tr(e.target.value);
                    reset();
                  }}
                />
                <select
                  value={lvl}
                  onChange={(e) => {
                    L(e.target.value);
                    reset();
                  }}
                >
                  <option value="">所有層級</option>
                  {Object.keys(colors).map((v) => (
                    <option key={v}>{v}</option>
                  ))}
                </select>
                <button
                  onClick={() => {
                    Q("");
                    Tr("");
                    L("");
                    reset();
                  }}
                >
                  <RotateCcw />
                  清除
                </button>
                {live && (
                  <button
                    onClick={() => {
                      Follow(!follow);
                      A(0);
                      Page(result.page);
                    }}
                  >
                    {follow ? <Pause /> : <ArrowDownToLine />}
                    {follow ? "暫停跟隨" : "跟隨最新"}
                  </button>
                )}
              </div>
              {!job ? (
                <div className="empty">
                  <Activity />
                  <h2>選擇來源，開始擷取</h2>
                  <p>從左側選取 Container，或從 History 匯入既有 ZIP。</p>
                  {demo && (
                    <button
                      className="primary"
                      disabled={!keys.length || busy}
                      onClick={start}
                    >
                      <Play />
                      載入示範資料
                    </button>
                  )}
                </div>
              ) : (
                <>
                  {tab === 1 &&
                    (tr ? (
                      <Timeline
                        key={k + params}
                        points={points}
                        total={result.total}
                        job={job}
                        chosen={chosen}
                        pick={pick}
                      />
                    ) : (
                      <div className="hint">
                        輸入 Trace ID 或點擊下方列表中的 Trace
                        ID，展開服務時間軸。
                      </div>
                    ))}
                  <div className="grid">
                    <section>
                      <div className="line head">
                        <span>時間 ↑</span>
                        <span>服務</span>
                        <span>層級</span>
                        <span>訊息</span>
                        <span>Trace ID</span>
                      </div>
                      <div ref={scroll} className="scroll">
                        {!result.rows.length && (
                          <p className="none">
                            {live
                              ? "等待符合條件的 Log…"
                              : "無符合資料，請檢查篩選或來源狀態。"}
                          </p>
                        )}
                        <div
                          style={{
                            height: virt.getTotalSize(),
                            position: "relative",
                          }}
                        >
                          {virt.getVirtualItems().map((item) => {
                            const r = result.rows[item.index],
                              s = job.sources[r.src];
                            return (
                              <div
                                key={r.id}
                                className={
                                  "line row " +
                                  (chosen === r.id ? "selected" : "")
                                }
                                style={{
                                  transform: "translateY(" + item.start + "px)",
                                }}
                                onClick={() => pick(r.id)}
                              >
                                <span title={date(r.t)}>{clock(r.t)}</span>
                                <span title={s?.key}>{s?.app}</span>
                                <b style={{ color: color(r.lvl) }}>{r.lvl}</b>
                                <span>{r.msg}</span>
                                <button
                                  title={r.tr}
                                  onClick={(e) => {
                                    e.stopPropagation();
                                    trace(r.tr);
                                  }}
                                >
                                  {r.tr || "—"}
                                </button>
                              </div>
                            );
                          })}
                        </div>
                      </div>
                      <footer>
                        {result.total.toLocaleString()} /{" "}
                        {job.count.toLocaleString()} 筆<i />
                        <button
                          disabled={!result.page}
                          onClick={() => {
                            reset();
                            Page(result.page - 1);
                            virt.scrollToOffset(0);
                          }}
                        >
                          <ChevronLeft />
                        </button>
                        {result.page + 1} /{" "}
                        {Math.max(1, Math.ceil(result.total / 500))}
                        <button
                          disabled={(result.page + 1) * 500 >= result.total}
                          onClick={() => {
                            reset();
                            Page(result.page + 1);
                            virt.scrollToOffset(0);
                          }}
                        >
                          <ChevronRight />
                        </button>
                      </footer>
                    </section>
                    {detail && src && (
                      <div className="drawer">
                        <div className="tools">
                          <b>日誌詳情</b>
                          <i />
                          <button
                            onClick={() => {
                              Page(result.page);
                              A(0);
                            }}
                          >
                            <X />
                          </button>
                        </div>
                        <b style={{ color: color(detail.lvl) }}>{detail.lvl}</b>
                        　{date(detail.t)} {clock(detail.t)}
                        <label>Pod / Container</label>
                        {src.key}
                        <label>Trace ID</label>
                        <button onClick={() => trace(detail.tr)}>
                          {detail.tr || "—"}
                          <Focus />
                        </button>
                        <div className="tools">
                          <label>Raw Log</label>
                          <i />
                          <button
                            onClick={() =>
                              navigator.clipboard.writeText(detail.raw)
                            }
                          >
                            <Copy />
                            複製
                          </button>
                        </div>
                        <pre>{detail.raw}</pre>
                      </div>
                    )}
                  </div>
                </>
              )}
            </>
          )}
        </article>
      </main>
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
