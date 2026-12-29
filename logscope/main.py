from typing import Optional
from timestamps import parse_timestamp
import asyncio as aio, re, os, sys, json, sqlite3, secrets, argparse, webbrowser, zipfile, tempfile, time, threading, shutil
from pathlib import Path
from datetime import datetime, timezone, timedelta
from contextlib import closing, asynccontextmanager
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import StreamingResponse, FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.background import BackgroundTask
from pydantic import BaseModel, Field
import uvicorn

ROOT = Path(__file__).resolve().parent
DATA = Path(os.getenv("KLV_HOME", Path.home() / ".kube-log-viewer"))
DATA.mkdir(mode=0o700, parents=True, exist_ok=True)
jobs = {}
catalog = {}
token = secrets.token_hex(24)
demo = False
port = 18080


def now():
    return datetime.now(timezone.utc)


def iso(t):
    return t.isoformat().replace("+00:00", "Z")


def path(k):
    if not re.fullmatch("[0-9a-f]{16}", k):
        raise HTTPException(404)
    return DATA / (k + ".db")


def db(k):
    p = path(k)
    if not p.exists():
        raise HTTPException(404)
    c = sqlite3.connect(p)
    c.row_factory = sqlite3.Row
    return c


def init(m):
    k = m["id"]
    with closing(sqlite3.connect(path(k))) as c:
        c.executescript("""PRAGMA journal_mode=WAL;
        CREATE TABLE meta(json);
        CREATE TABLE logs(id INTEGER PRIMARY KEY,t INTEGER,src INTEGER,lvl TEXT,tr TEXT,msg TEXT,raw BLOB);
        CREATE INDEX clock ON logs(t);
        CREATE INDEX trace ON logs(tr,t);""")
        c.execute("insert into meta values(?)", (json.dumps(m),))
        c.commit()


def save(c, m):
    c.execute("update meta set json=?", (json.dumps(m),))
    c.commit()


def meta(k):
    if k in jobs:
        return jobs[k][0]
    with closing(db(k)) as c:
        return json.loads(c.execute("select json from meta").fetchone()[0])


def executable():
    if demo:
        return (
            [sys.executable, "--fake"]
            if getattr(sys, "frozen", False)
            else [sys.executable, str(ROOT / "fake.py")]
        )
    if not shutil.which("kubectl"):
        raise ValueError("找不到 kubectl，請確認 PATH 或使用 --demo")
    return ["kubectl"]


async def spawn(*args):
    return await aio.create_subprocess_exec(
        *executable(),
        *args,
        stdin=aio.subprocess.DEVNULL,
        stdout=aio.subprocess.PIPE,
        stderr=aio.subprocess.PIPE,
        limit=8 * 1024 * 1024,
    )


async def kill(p):
    if p.returncode is None:
        try:
            p.kill()
        except ProcessLookupError:
            pass
        await p.communicate()


async def run(*args):
    try:
        p = await spawn(*args)
        try:
            out, err = await aio.wait_for(p.communicate(), 25)
        finally:
            await kill(p)
        if p.returncode:
            raise ValueError(err.decode(errors="replace")[-900:])
        return out.decode()
    except Exception as e:
        raise HTTPException(400, str(e) or "kubectl 逾時")


async def contexts():
    names = (await run("config", "get-contexts", "-o", "name")).splitlines()
    try:
        current = (await run("config", "current-context")).strip()
    except HTTPException:
        current = ""
    return dict(names=names, current=current, demo=demo)


def check(s):
    if not re.fullmatch("[a-z0-9][a-z0-9.-]{0,252}", s):
        raise HTTPException(400, "名稱無效")
    return s


def ctx(s):
    if not s or len(s) > 512 or "\0" in s:
        raise HTTPException(400, "Context 無效")
    return "--context=" + s


async def namespaces(context: str):
    return [
        r["metadata"]["name"]
        for r in json.loads(await run(ctx(context), "get", "namespaces", "-o", "json"))[
            "items"
        ]
    ]


async def pods(context: str, ns: str):
    rows = []
    for pod in json.loads(
        await run(ctx(context), "get", "pods", "-n", check(ns), "-o", "json")
    )["items"]:
        md = pod["metadata"]
        labels = md.get("labels", {})
        name = check(md["name"])
        appname = (
            labels.get("app.kubernetes.io/name")
            or labels.get("app")
            or re.sub("-[a-z0-9]{8,10}-[a-z0-9]{5}$", "", name)
        )
        for s in ("containers", "initContainers", "ephemeralContainers"):
            for cont in pod["spec"].get(s, []):
                cn = check(cont["name"])
                rows.append(
                    dict(
                        key=name + "/" + cn,
                        pod=name,
                        container=cn,
                        app=appname,
                        phase=pod.get("status", {}).get("phase", ""),
                    )
                )
    catalog[context, ns] = {x["key"]: x for x in rows}
    return rows


level = re.compile(r"\b(TRACE|DEBUG|INFO|WARN(?:ING)?|ERROR|FATAL)\b", re.I)
trace = re.compile(
    r"""(?i)(?:x[-_])?trace[-_ .]?id["']?\s*[:=]\s*["']?([\w.:-]+)|\[([a-f\d]{16,32})[-,\]]"""
)


def parse(raw):
    s = raw.decode(errors="replace").rstrip()
    match = level.search(s)
    tr = trace.search(s)
    lv = match[1].upper() if match else "OTHER"
    tid = (tr[1] or tr[2]) if tr else ""
    msg = s
    if s.startswith("{"):
        try:
            d = json.JSONDecoder().raw_decode(s)[0]
            lv = str(d.get("level", d.get("severity", lv))).upper()
            msg = str(d.get("message", d.get("msg", s)))
        except (ValueError, AttributeError):
            pass
    elif match:
        msg = s[match.end() :].strip(" ]-:") or s
    return ("WARN" if lv == "WARNING" else lv), tid, msg.split("\n")[0][:1500]


continuation = re.compile(
    rb"^(?:\s|Caused by:|Suppressed:|\.\.\. |[\w.$]+(?:Exception|Error|Throwable)\b|\r?\n)"
)


def millis(d):
    return int(d.timestamp() * 1000)


async def read_source(m, i, q, live):
    r = m["sources"][i]
    p = None
    buf = bytearray()
    stamp = 0
    errtask = None

    def flush():
        nonlocal buf
        if buf:
            raw = bytes(buf)
            buf = bytearray()
            q.put_nowait((stamp, i, *parse(raw), raw))

    try:
        r["status"] = "讀取中"
        args = [
            ctx(m["context"]),
            "logs",
            "-n",
            m["ns"],
            r["pod"],
            "-c",
            r["container"],
            "--timestamps=true",
            "--since-time=" + m["start"],
            "--tail=-1",
        ]
        if live:
            args.append("--follow")
        p = await spawn(*args)
        errtask = aio.create_task(p.stderr.read())
        while True:
            try:
                line = (
                    await aio.wait_for(p.stdout.readline(), 0.35)
                    if live and buf
                    else await p.stdout.readline()
                )
            except aio.TimeoutError:
                flush()
                continue
            if not line:
                break
            prefix, _, body = line.partition(b" ")
            t = millis(parse_timestamp(prefix.decode()))
            if m["end"] is not None and t > m["end"]:
                continue
            if t < m["begin"]:
                continue
            if not buf or not continuation.match(body) or len(buf) > 4000000:
                flush()
                stamp = t
            buf.extend(body)
            while q.qsize() > 3000:
                await aio.sleep(0.02)
        rc = await p.wait()
        err = (await errtask).decode(errors="replace")
        if rc:
            raise ValueError(err[-800:] or f"kubectl exit {rc}")
        r["status"] = "完成" if not live else "串流已結束"
    except aio.CancelledError:
        r["status"] = "已停止"
    except Exception as e:
        r.update(status="失敗", error=str(e))
    finally:
        flush()
        if errtask:
            errtask.cancel()
            await aio.gather(errtask, return_exceptions=True)
        if p:
            await kill(p)


def insert(c, batch, m):
    c.executemany("insert into logs(t,src,lvl,tr,msg,raw) values(?,?,?,?,?,?)", batch)
    for t, i, *_ in batch:
        r = m["sources"][i]
        r["count"] += 1
        r.setdefault("first", t)
        r["last"] = t
        m["count"] += 1
    save(c, m)


async def capture(m, stop, live):
    k = m["id"]
    q = aio.Queue()
    sem = aio.Semaphore(20 if live else 6)

    async def one(i):
        async with sem:
            await read_source(m, i, q, live)

    tasks = [aio.create_task(one(i)) for i in range(len(m["sources"]))]
    c = db(k)
    try:
        while True:
            if stop.is_set() or (live and m["end"] and millis(now()) >= m["end"]):
                for task in tasks:
                    if not task.done():
                        task.cancel()
                await aio.gather(*tasks, return_exceptions=True)
            batch = []
            while not q.empty() and len(batch) < 4000:
                batch.append(q.get_nowait())
            if batch:
                insert(c, batch, m)
            if all(x.done() for x in tasks) and q.empty():
                break
            await aio.sleep(0.08)
        m["state"] = "已停止" if stop.is_set() else "完成"
    except Exception as e:
        c.rollback()
        m.update(state="失敗", error=str(e))
    finally:
        for task in tasks:
            if not task.done():
                task.cancel()
        await aio.gather(*tasks, return_exceptions=True)
        for r in m["sources"]:
            if r["status"] in ("等待", "讀取中"):
                r["status"] = "已停止"
            if not r["count"] and r["status"] == "完成":
                r["status"] = "無資料"
        if any(r.get("error") for r in m["sources"]):
            m["state"] = "部分失敗" if m["count"] else "失敗"
        jobs.pop(k, None)
        try:
            save(c, m)
        finally:
            c.close()


@asynccontextmanager
async def lifespan(app):
    for f in DATA.glob("????????????????.db"):
        try:
            m = meta(f.stem)
            if m["state"] == "擷取中":
                m["state"] = "中斷"
                with closing(db(f.stem)) as c:
                    save(c, m)
        except Exception:
            pass
    yield
    active = list(jobs.values())
    for _, s, _ in active:
        s.set()
    await aio.gather(*(j for _, _, j in active), return_exceptions=True)


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def guard(req: Request, call):
    h = f"127.0.0.1:{port}"
    if (
        req.headers.get("host") != h
        or req.headers.get("origin", "http://" + h) != "http://" + h
        or req.headers.get("sec-fetch-site") == "cross-site"
        or (req.url.path.startswith("/api") and req.cookies.get("klv") != token)
    ):
        return JSONResponse({"detail": "Forbidden"}, 403)
    res = await call(req)
    if req.url.path == "/":
        res.set_cookie("klv", token, httponly=True, samesite="strict")
    res.headers["Content-Security-Policy"] = (
        "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; object-src 'none'"
    )
    res.headers["Cache-Control"] = "no-store"
    return res


app.get("/api/contexts")(contexts)
app.get("/api/namespaces")(namespaces)
app.get("/api/pods")(pods)


class Options(BaseModel):
    context: str
    ns: str
    keys: list[str] = Field(min_length=1, max_length=100)
    start: Optional[datetime] = None
    end: Optional[datetime] = None
    minutes: int = Field(10, ge=0, le=525600)
    duration: int = Field(5, ge=0, le=10080)
    live: bool = False


@app.post("/api/start")
async def start(o: Options):
    if len(jobs) >= 3 or (o.live and len(o.keys) > 20):
        raise HTTPException(400, "最多同時 3 個任務，每次即時擷取最多 20 個來源")
    try:
        rows = [
            dict(catalog[o.context, o.ns][key], count=0, status="等待")
            for key in dict.fromkeys(o.keys)
        ]
    except KeyError:
        raise HTTPException(400, "請重新整理來源")
    n = now()
    a = o.start or n - timedelta(minutes=o.minutes)
    b = (
        (n + timedelta(minutes=o.duration) if o.duration else None)
        if o.live
        else o.end or n
    )
    if not a.tzinfo or (b and (not b.tzinfo or a > b)):
        raise HTTPException(400, "時間範圍無效")
    k = secrets.token_hex(8)
    m = dict(
        id=k,
        created=millis(n),
        state="擷取中",
        live=o.live,
        context=o.context,
        ns=o.ns,
        sources=rows,
        start=iso(a),
        begin=millis(a),
        end=millis(b) if b else None,
        count=0,
    )
    init(m)
    stop = aio.Event()
    jobs[k] = (m, stop, aio.create_task(capture(m, stop, o.live)))
    return m


@app.post("/api/{k}/stop")
async def stop(k: str):
    if k in jobs:
        jobs[k][1].set()
    return True


@app.get("/api/{k}/stream")
async def stream(k: str):
    async def events():
        while True:
            m = meta(k)
            yield "data: " + json.dumps(m) + "\n\n"
            if k not in jobs:
                break
            await aio.sleep(0.35)

    return StreamingResponse(events(), media_type="text/event-stream")


@app.get("/api/history")
def history():
    rows = []
    for f in DATA.glob("????????????????.db"):
        try:
            rows.append(meta(f.stem))
        except Exception:
            pass
    return sorted(rows, key=lambda r: -r["created"])


@app.delete("/api/{k}")
def delete(k: str):
    if k in jobs:
        raise HTTPException(409, "請先停止擷取")
    for suffix in ("", "-wal", "-shm"):
        Path(str(path(k)) + suffix).unlink(missing_ok=True)
    return True


def filters(q, tr, lvl):
    parts = []
    args = []
    for col, v in [("tr", tr), ("lvl", lvl)]:
        if v:
            parts.append(col + "=?")
            args.append(v)
    if q:
        parts.append("instr(lower(cast(raw as text)),lower(?))>0")
        args.append(q)
    return (" where " + " and ".join(parts) if parts else ""), args


@app.get("/api/{k}/logs")
def logs(
    k: str,
    q: str = "",
    tr: str = "",
    lvl: str = "",
    page: int = 0,
    focus: int = 0,
    chart: bool = False,
):
    w, a = filters(q, tr, lvl)
    with closing(db(k)) as c:
        c.execute("begin")
        n = c.execute("select count(*) from logs" + w, a).fetchone()[0]
        if chart:
            return dict(
                total=n,
                points=[
                    list(r)
                    for r in c.execute(
                        "select id,t,src,lvl,substr(msg,1,160) from logs"
                        + w
                        + " order by t,id limit 50000",
                        a,
                    )
                ],
            )
        if focus:
            page = (
                c.execute(
                    "select count(*) from logs"
                    + w
                    + (" and" if w else " where")
                    + " (t,id)<(select t,id from logs where id=?)",
                    a + [focus],
                ).fetchone()[0]
                // 500
            )
        page = max(0, min(page if page >= 0 else n // 500, (n - 1) // 500))
        return dict(
            total=n,
            page=page,
            rows=[
                dict(r)
                for r in c.execute(
                    "select id,t,src,lvl,tr,msg from logs"
                    + w
                    + " order by t,id limit 500 offset ?",
                    a + [500 * page],
                )
            ],
        )


@app.get("/api/{k}/detail/{idx}")
def detail(k: str, idx: int):
    with closing(db(k)) as c:
        r = c.execute("select * from logs where id=?", (idx,)).fetchone()
        if not r:
            raise HTTPException(404)
        return dict(dict(r), raw=r["raw"].decode(errors="replace"))


@app.get("/api/{k}/export")
def export(k: str, q: str = "", tr: str = "", lvl: str = ""):
    import base64

    w, a = filters(q, tr, lvl)
    with closing(db(k)) as c, tempfile.NamedTemporaryFile(delete=False) as tmp:
        c.execute("begin")
        m = json.loads(c.execute("select json from meta").fetchone()[0])
        m["filter"] = dict(q=q, tr=tr, lvl=lvl)
        for r in m["sources"]:
            r["count"] = 0
            r.pop("first", None)
            r.pop("last", None)
        for i, n, first, last in c.execute(
            "select src,count(*),min(t),max(t) from logs" + w + " group by src", a
        ):
            m["sources"][i].update(count=n, first=first, last=last)
        m["count"] = c.execute("select count(*) from logs" + w, a).fetchone()[0]
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("metadata.json", json.dumps(m, ensure_ascii=False, indent=2))

            def data():
                return c.execute("select t,src,raw from logs" + w + " order by t,id", a)

            with z.open("events.jsonl", "w", force_zip64=True) as f:
                for t, i, b in data():
                    f.write(
                        (
                            json.dumps([t, i, base64.b64encode(b).decode()]) + "\n"
                        ).encode()
                    )
            with z.open("merged.log", "w", force_zip64=True) as f:
                for t, i, b in data():
                    f.write(
                        (
                            iso(datetime.fromtimestamp(t / 1000, timezone.utc))
                            + " "
                            + m["sources"][i]["key"]
                            + " "
                        ).encode()
                        + b
                    )
            for i, r in enumerate(m["sources"]):
                with z.open(
                    "raw/" + check(r["pod"]) + "_" + check(r["container"]) + ".log",
                    "w",
                    force_zip64=True,
                ) as f:
                    for row in c.execute(
                        "select raw from logs"
                        + w
                        + (" and" if w else " where")
                        + " src=? order by id",
                        a + [i],
                    ):
                        f.write(row[0])
    return FileResponse(
        tmp.name,
        filename="capture-" + k + ".zip",
        background=BackgroundTask(os.unlink, tmp.name),
    )


def unpack(f):
    import base64

    k = secrets.token_hex(8)
    try:
        with zipfile.ZipFile(f) as z:
            if (
                z.getinfo("metadata.json").file_size > 1000000
                or z.getinfo("events.jsonl").file_size > 2**31
            ):
                raise ValueError()
            src = json.loads(z.read("metadata.json"))
            rows = []
            for r in src["sources"]:
                pod, cn = check(r["pod"]), check(r["container"])
                rows.append(
                    dict(
                        pod=pod,
                        container=cn,
                        key=pod + "/" + cn,
                        app=str(r["app"])[:253],
                        count=0,
                        status="匯入",
                    )
                )
            if not 0 < len(rows) <= 100:
                raise ValueError()
            m = dict(
                id=k,
                created=millis(now()),
                context=str(src["context"]),
                ns=check(src["ns"]),
                state="已匯入",
                count=0,
                sources=rows,
            )
            init(m)
            with closing(db(k)) as c, z.open("events.jsonl") as data:
                batch = []
                while line := data.readline(24000000):
                    t, i, b = json.loads(line)
                    if (
                        type(i) != int
                        or not 0 <= i < len(rows)
                        or type(t) != int
                        or not 0 <= t < 1e14
                    ):
                        raise ValueError()
                    raw = base64.b64decode(b, validate=True)
                    batch.append((t, i, *parse(raw), raw))
                    if len(batch) == 500:
                        insert(c, batch, m)
                        batch = []
                insert(c, batch, m)
            return m
    except Exception:
        path(k).unlink(missing_ok=True)
        raise HTTPException(400, "無法匯入，請使用本工具匯出的 ZIP（事件檔限 2 GiB）")


@app.post("/api/import")
async def restore(req: Request):
    with tempfile.TemporaryFile() as f:
        async for chunk in req.stream():
            if f.tell() + len(chunk) > 2**31:
                raise HTTPException(413)
            f.write(chunk)
        return await aio.to_thread(unpack, f)


app.mount("/", StaticFiles(directory=ROOT / "static", html=True), name="web")
if __name__ == "__main__":
    if "--fake" in sys.argv:
        import fake

        fake.main(sys.argv[2:])
        sys.exit()
    parser = argparse.ArgumentParser()
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--port", type=int, default=18080)
    args = parser.parse_args()
    port = args.port
    demo = args.demo
    if not args.no_browser:
        threading.Timer(
            1.2, lambda: webbrowser.open(f"http://127.0.0.1:{port}/")
        ).start()
    uvicorn.run(app, host="127.0.0.1", port=port, access_log=False, proxy_headers=False)
