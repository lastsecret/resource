"""Single project per database. Serialize mutations on the project row."""

from contextlib import contextmanager, asynccontextmanager
from contextvars import ContextVar
from typing import Literal
import hashlib, os, json, secrets
from datetime import datetime, timezone
from pathlib import Path
import sqlalchemy as s
from pydantic import BaseModel, Field, ConfigDict
from fastapi import FastAPI, HTTPException, Response
from fastapi.responses import FileResponse, JSONResponse
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings

BASE = Path(__file__).parent
url = os.getenv("DATABASE_URL", "sqlite:///hub.db")
db = s.create_engine(
    url,
    pool_pre_ping=True,
    connect_args={"timeout": 30} if url.startswith("sqlite") else {},
)
meta = s.MetaData()
C, S, I = s.Column, s.String, s.Integer
gate = s.Table(
    "project_lock", meta, C("id", I, primary_key=True), C("seq", I, nullable=False)
)
forms = s.Table(
    "forms",
    meta,
    C("id", S(50), primary_key=True),
    C("name", S(120)),
    C("level", S(2)),
    C("revision", I),
    C("reason", S(500)),
)
branches = s.Table(
    "form_branches",
    meta,
    C("form", S(50), s.ForeignKey("forms.id"), primary_key=True),
    C("branch", S(64), unique=True, nullable=False),
)
tasks = s.Table(
    "tasks",
    meta,
    C("id", S(80), primary_key=True),
    C("kind", S(12)),
    C("form", S(50)),
    C("revision", I),
    C("status", S(15), index=True),
    C("assignee", S(80)),
    C("lastProcessedAt", S(40)),
    C("confidence", s.Float),
    C("identity_key", S(64), unique=True),
    C("source", s.JSON),
)
links = s.Table(
    "dependencies",
    meta,
    C("form", S(50), primary_key=True),
    C("revision", I, primary_key=True),
    C("api", S(80), primary_key=True),
)
logs = s.Table(
    "history",
    meta,
    C("id", I, primary_key=True),
    C("task", S(80), index=True),
    C("at", S(40)),
    C("actor", S(80)),
    C("action", S(30)),
    C("payload", s.JSON),
)
P, W, D = "PENDING", "IN_PROGRESS", "COMPLETED"
Kind = Literal["PRECHECK", "A", "API", "B", "C"]
tokens = json.loads(os.getenv("HUB_TOKENS", "{}"))
admins = os.getenv("HUB_ADMINS", "").split(",")
user = ContextVar("identity", default=None)


def initialize():
    meta.create_all(db)
    try:
        with db.begin() as c:
            if not c.scalar(s.select(gate.c.id)):
                c.execute(gate.insert().values(id=1, seq=0))
                new_task(c, "PRECHECK", "PRECHECK")
    except s.exc.IntegrityError:
        with db.connect() as c:
            if not c.scalar(s.select(gate.c.id)):
                raise

    # Recover assignments for v0.1.0, including older analysis revisions.
    with transaction(True) as c:
        started = (
            s.select(tasks.c.form)
            .join(logs, logs.c.task == tasks.c.id)
            .where(
                logs.c.action == "claim",
                tasks.c.form.is_not(None),
                tasks.c.form.not_in(s.select(branches.c.form)),
            )
            .distinct()
        )
        for form in list(c.scalars(started)):
            assign_branch(c, form)


def assign_branch(c, form):
    c.execute(branches.insert().values(form=form, branch="form/" + form))


@contextmanager
def transaction(write=False):
    with db.begin() as c:
        if write:
            # SQLite obtains its writer lock before any read. InnoDB locks this row.
            c.execute(gate.update().where(gate.c.id == 1).values(seq=gate.c.seq + 1))
        elif db.dialect.name == "sqlite":
            c.exec_driver_sql("BEGIN")
        yield c


def require(ok, msg="工項狀態或負責人已變更", code=409):
    if not ok:
        raise HTTPException(code, msg)


def authorize(actor, admin=False):
    require(actor.strip() and len(actor) <= 80, "請指定執行人", 422)
    require(
        not tokens or (user.get() == actor and (not admin or actor in admins)),
        "無操作權限",
        403,
    )


def now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def new_task(c, id, kind, form=None, revision=1, **kw):
    c.execute(
        tasks.insert().values(
            id=id, kind=kind, form=form, revision=revision, status=P, **kw
        )
    )


def stage(f, k):
    return f"{f['id']}-{f['revision']}-{k}"


def stages(c, f):
    for k in "ABC":
        new_task(c, stage(f, k), k, f["id"], f["revision"])


def get(c, tab, id):
    row = c.execute(s.select(tab).where(tab.c.id == id)).mappings().first()
    require(row and row["id"] == id, "找不到指定項目", 404)
    return dict(row)


def record(c, t, actor, action, payload, **changes):
    at = now()
    check = s.and_(
        tasks.c.id == t["id"],
        tasks.c.status == t["status"],
        tasks.c.assignee == t["assignee"],
        tasks.c.revision == t["revision"],
    )
    require(
        c.execute(
            tasks.update().where(check).values(lastProcessedAt=at, **changes)
        ).rowcount
        == 1
    )
    c.execute(
        logs.insert().values(
            task=t["id"], actor=actor, action=action, at=at, payload=payload
        )
    )
    return get(c, tasks, t["id"])


def owned(c, id, actor):
    authorize(actor)
    t = get(c, tasks, id)
    require(t["status"] == W and t["assignee"] == actor)
    if t["form"]:
        require(get(c, forms, t["form"])["revision"] == t["revision"], "已改版")
    return t


def cases(report):
    return [
        x
        for x in report.get("cases", [])
        if x["result"] == "PASS" and not x.get("emptyUnexpected")
    ]


def overview(c):
    fs = {
        r.id: dict(r._mapping, dependencies=[])
        for r in c.execute(
            s.select(forms, branches.c.branch)
            .outerjoin(branches, branches.c.form == forms.c.id)
            .order_by(forms.c.id)
        )
    }
    ts = {
        r.id: dict(r._mapping, eligible=False)
        for r in c.execute(s.select(tasks).order_by(tasks.c.id))
        if not r.form or fs[r.form]["revision"] == r.revision
    }
    apis = {k: t for k, t in ts.items() if t["kind"] == "API"}
    for t in ts.values():
        if t["kind"] in ("PRECHECK", "A", "API"):
            t["eligible"] = t["status"] == P
        if t["kind"] == "API":
            t.update(forms=[], unlocks=0)
    for r in c.execute(s.select(links).order_by(links.c.api)):
        if fs[r.form]["revision"] == r.revision:
            fs[r.form]["dependencies"].append(r.api)
            apis[r.api]["forms"].append(r.form)
    for f in fs.values():
        a, b, test = [ts[stage(f, k)] for k in "ABC"]
        deps = [apis[k] for k in f["dependencies"]]
        left = [d for d in deps if d["status"] != D]
        confirmed = a["status"] == D
        if confirmed and len(left) == 1:
            left[0]["unlocks"] += 1
        b["eligible"] = confirmed and not left and b["status"] == P
        test["eligible"] = b["status"] == D and test["status"] == P
        f.update(
            A=a,
            B=b,
            C=test,
            confidence=test["confidence"] if test["status"] == D else None,
            api=(
                {
                    "done": len(deps) - len(left),
                    "total": len(deps),
                    "pending": sum(d["status"] == P for d in deps),
                }
                if confirmed
                else None
            ),
            assignee=next(
                (t["assignee"] for t in (a, b, test) if t["status"] == W), None
            ),
            lastProcessedAt=max(
                (t["lastProcessedAt"] for t in (a, b, test) if t["lastProcessedAt"]),
                default=None,
            ),
        )
    return (
        dict(
            forms=list(fs.values()), apis=list(apis.values()), precheck=ts["PRECHECK"]
        ),
        ts,
    )


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    actor: str = Field(min_length=1, max_length=80)


class Form(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    id: str = Field(pattern=r"^[A-Z][A-Z0-9_-]{0,49}$")
    name: str = Field(min_length=1, max_length=120)
    level: Literal["L1", "L2", "L3"] = "L1"
    reason: str = Field(default="", max_length=500)


class Batch(Input):
    forms: list[Form] = Field(min_length=1)


class Claim(Input):
    kinds: list[Kind] = Field(min_length=1)
    taskId: str | None = None
    vbRuntime: bool = False
    browser: bool = False


class Note(Input):
    message: str = Field(min_length=1, max_length=4000)


class Transfer(Note):
    to: str | None = Field(default=None, min_length=1, max_length=80)


class Source(Input):
    analysisRevision: int = Field(ge=1)
    filePath: str = Field(min_length=1, max_length=500)
    namespace: str = Field(max_length=300)
    method: str = Field(min_length=1, max_length=1000)


class Case(BaseModel):
    name: str = Field(min_length=1)
    result: Literal["PASS", "FAIL", "UNTESTED", "UNKNOWN"]
    critical: bool = False
    emptyUnexpected: bool = False
    evidence: str = ""


class Delivery(Input):
    evidence: str = Field(min_length=1)
    apiIds: list[str] | None = None
    unresolved: int = Field(default=0, ge=0)
    cases: list[Case] | None = None
    forms: list[Form] | None = None
    revision: int | None = None


def add(c, items):
    require(len(set(x.id for x in items)) == len(items), "表單編號重複")
    existing = set(c.scalars(s.select(forms.c.id)))
    require(not existing.intersection(x.id for x in items), "表單已存在")
    for item in items:
        f = dict(item.model_dump(), revision=1)
        c.execute(forms.insert().values(**f))
        stages(c, f)
    return {"created": len(items)}


def board(offset: int = 0, limit: int | None = None) -> dict:
    """Read Form and API tasks. Use limit=10 and offset for bounded pages of both lists."""
    with transaction() as c:
        data, _ = overview(c)
        require(offset >= 0 and (limit is None or limit > 0), "分頁參數不正確", 422)
        data["totals"] = {k: len(data[k]) for k in ("forms", "apis")}
        for key in ("forms", "apis"):
            data[key] = data[key][offset : offset + limit if limit else None]
        return dict(data, user=user.get(), demo=os.getenv("HUB_DEMO") == "1")


def add_forms(data: Batch) -> dict:
    """Import classified forms directly, or use the one-time PRECHECK task."""
    authorize(data.actor, True)
    with transaction(True) as c:
        return add(c, data.forms)


def detail(id: str, api=False):
    with transaction() as c:
        data, _ = overview(c)
        row = next((r for r in data["apis" if api else "forms"] if r["id"] == id), None)
        require(row, "找不到項目", 404)
        ids = [id] if api else s.select(tasks.c.id).where(tasks.c.form == id)
        row["history"] = [
            dict(r._mapping)
            for r in c.execute(
                s.select(logs).where(logs.c.task.in_(ids)).order_by(logs.c.id.desc())
            )
        ]
        if not api:
            row["revisions"] = [
                dict(r._mapping)
                for r in c.execute(s.select(links).where(links.c.form == id))
            ]
        return row


def form_detail(id: str) -> dict:
    """Read Form tasks, evidence, dependencies and history."""
    return detail(id)


def api_forms(id: str) -> dict:
    """Read API source, linked Form IDs and history."""
    return detail(id, True)


def claim(data: Claim) -> dict | None:
    """Atomically claim one ready task. C requires vbRuntime and browser. Null means no work."""
    authorize(data.actor)
    with transaction(True) as c:
        _, ts = overview(c)
        for k in data.kinds:
            if k == "C" and not (data.vbRuntime and data.browser):
                continue
            for t in ts.values():
                if (
                    t["kind"] == k
                    and t["eligible"]
                    and (not data.taskId or data.taskId == t["id"])
                ):
                    result = record(
                        c, t, data.actor, "claim", {}, status=W, assignee=data.actor
                    )
                    if t["form"]:
                        if not c.scalar(
                            s.select(branches.c.branch).where(
                                branches.c.form == t["form"]
                            )
                        ):
                            assign_branch(c, t["form"])
                        result["context"] = form_context(c, t)
                    return result
    return None


def form_context(c, t):
    f = get(c, forms, t["form"])
    return dict(
        f,
        branch=c.scalar(s.select(branches.c.branch).where(branches.c.form == f["id"])),
        apiIds=list(
            c.scalars(
                s.select(links.c.api).where(
                    links.c.form == f["id"], links.c.revision == f["revision"]
                )
            )
        ),
    )


def progress(id: str, data: Note) -> dict:
    """Record progress or a question without releasing ownership."""
    with transaction(True) as c:
        return record(
            c, owned(c, id, data.actor), data.actor, "progress", data.model_dump()
        )


def reassign(id: str, data: Transfer) -> dict:
    """Return to pool with to=null or transfer to a named worker."""
    with transaction(True) as c:
        t = get(c, tasks, id)
        authorize(data.actor, t["assignee"] != data.actor or bool(data.to))
        require(t["status"] == W)
        if t["form"]:
            require(get(c, forms, t["form"])["revision"] == t["revision"])
        require(not tokens or not data.to or data.to in tokens, "未知執行人", 422)
        return record(
            c,
            t,
            data.actor,
            "reassign",
            data.model_dump(),
            status=W if data.to else P,
            assignee=data.to,
        )


def register_api(id: str, data: Source) -> dict:
    """Register a VB method during A. Use repo-relative path and full signature."""
    path = data.filePath.replace(chr(92), "/")
    require(
        ":" not in path and ".." not in path.split("/") and not path.startswith("/"),
        "請使用相對路徑",
        422,
    )
    path = "/".join(p for p in path.split("/") if p and p != ".")
    require(path, "來源路徑不可為空", 422)
    source = dict(filePath=path, namespace=data.namespace, method=data.method)
    key = hashlib.sha256(
        json.dumps(
            [
                path.casefold(),
                data.namespace.casefold(),
                "".join(data.method.casefold().split()),
            ]
        ).encode()
    ).hexdigest()
    with transaction(True) as c:
        f = get(c, forms, id)
        require(data.analysisRevision == f["revision"], "分析版本已更新")
        a = owned(c, stage(f, "A"), data.actor)
        api = c.scalar(s.select(tasks.c.id).where(tasks.c.identity_key == key))
        created = not api
        if created:
            api = "A%04d" % (
                1
                + c.scalar(
                    s.select(s.func.count())
                    .select_from(tasks)
                    .where(tasks.c.kind == "API")
                )
            )
            new_task(c, api, "API", identity_key=key, source=source)
        if api not in form_context(c, a)["apiIds"]:
            c.execute(links.insert().values(form=id, revision=f["revision"], api=api))
            record(c, a, data.actor, "register", dict(apiId=api, **source))
        return dict(apiTaskId=api, created=created, status=get(c, tasks, api)["status"])


def complete(id: str, data: Delivery) -> dict:
    """Deliver evidence. A requires exact apiIds (including []), C requires cases, API needs revision, PRECHECK needs forms."""
    with transaction(True) as c:
        t = owned(c, id, data.actor)
        if t["kind"] == "PRECHECK":
            require(data.forms, "請提供預檢清單")
            add(c, data.forms)
        if t["kind"] == "A":
            require(
                data.apiIds is not None
                and not data.unresolved
                and sorted(data.apiIds) == sorted(form_context(c, t)["apiIds"]),
                "請確認完整 API 清單並解決所有必要操作",
            )
        if t["kind"] == "API":
            require(data.revision == t["revision"], "請確認 API 版本")
        if t["kind"] == "C":
            require(data.cases is not None, "請提交測試清單")
            require(len({x.name for x in data.cases}) == len(data.cases), "案例名重複")
        report = data.model_dump(exclude_none=True)
        score = (
            round(100 * len(cases(report)) / len(data.cases), 1)
            if t["kind"] == "C" and data.cases
            else None
        )
        return record(
            c,
            t,
            data.actor,
            "complete",
            report,
            status=D,
            assignee=None,
            confidence=score,
        )


def revise(id: str, data: Note) -> dict:
    """Admin starts a new analysis revision, retaining prior evidence."""
    authorize(data.actor, True)
    with transaction(True) as c:
        f = get(c, forms, id)
        for k in "ABC":
            old = get(c, tasks, stage(f, k))
            if old["status"] == W or k == "A":
                record(
                    c,
                    old,
                    data.actor,
                    "archive",
                    data.model_dump(),
                    assignee=None,
                    status=P if old["status"] == W else old["status"],
                )
        f["revision"] += 1
        c.execute(forms.update().where(forms.c.id == id).values(revision=f["revision"]))
        stages(c, f)
        return f


def reopen_api(id: str, data: Note) -> dict:
    """Admin reopens an API. Invalidate dependent B/C work and retain its history."""
    authorize(data.actor, True)
    with transaction(True) as c:
        t = get(c, tasks, id)
        require(t["kind"] == "API" and t["status"] == D)
        data0, _ = overview(c)
        for f in data0["forms"]:
            if id not in f["dependencies"]:
                continue
            for k in "BC":
                if f[k]["status"] != P:
                    record(
                        c,
                        f[k],
                        data.actor,
                        "invalidate",
                        dict(api=id, message=data.message),
                        status=P,
                        assignee=None,
                        confidence=None,
                    )
        return record(
            c,
            t,
            data.actor,
            "reopen",
            data.model_dump(),
            status=P,
            revision=t["revision"] + 1,
        )


allowed = os.getenv("HUB_HOSTS", "localhost,127.0.0.1,[::1]").split(",")
hosts = allowed + [h + ":*" for h in allowed]
mcp = FastMCP(
    "Migration Hub",
    stateless_http=True,
    json_response=True,
    transport_security=TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=hosts,
        allowed_origins=[p + "://" + h for h in hosts for p in ("http", "https")],
    ),
)


@asynccontextmanager
async def lifespan(app):
    initialize()
    async with mcp.session_manager.run():
        yield


from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.staticfiles import StaticFiles

app = FastAPI(title="Migration Hub", lifespan=lifespan, docs_url=None, redoc_url=None)
app.mount("/assets", StaticFiles(directory=BASE / "assets"), name="assets")


@app.get("/docs", include_in_schema=False)
def docs():
    return get_swagger_ui_html(
        openapi_url="/openapi.json",
        title="Migration Hub API",
        swagger_js_url="/assets/swagger-ui-bundle.js",
        swagger_css_url="/assets/swagger-ui.css",
        swagger_favicon_url="data:,",
        swagger_ui_parameters={"validatorUrl": None},
    )


build_openapi = app.openapi


def schema():
    spec = build_openapi()
    if tokens:
        spec.setdefault("components", {}).setdefault("securitySchemes", {})[
            "Bearer"
        ] = {"type": "http", "scheme": "bearer"}
        spec["security"] = [{"Bearer": []}]
    return spec


app.openapi = schema


@app.middleware("http")
async def access(request, call_next):
    host = request.url.hostname
    if host not in [h.strip("[]") for h in allowed]:
        return JSONResponse({"detail": "Host not allowed"}, 400)
    if (
        not tokens
        and request.client
        and request.client.host not in ("127.0.0.1", "::1", "testclient")
    ):
        return JSONResponse(
            {"detail": "Configure HUB_TOKENS before remote access"}, 403
        )
    origin = request.headers.get("origin")
    if origin and origin not in [
        p + "://" + request.headers["host"] for p in ["http", "https"]
    ]:
        return JSONResponse({"detail": "Origin not allowed"}, 403)
    who = None
    if (
        tokens
        and not request.url.path.startswith("/assets/")
        and request.url.path
        not in ("/", "/docs", "/openapi.json", "/docs/oauth2-redirect")
    ):
        who = next(
            (
                name
                for name, key in tokens.items()
                if key
                and secrets.compare_digest(
                    request.headers.get("authorization", ""), "Bearer " + key
                )
            ),
            None,
        )
        if not who:
            return JSONResponse({"detail": "需要存取金鑰"}, 401)
    marker = user.set(who)
    try:
        return await call_next(request)
    finally:
        user.reset(marker)


@app.get("/", include_in_schema=False)
def home():
    return FileResponse(BASE / "index.html")


@app.post("/tasks/claim")
def http_claim(data: Claim):
    return claim(data) or Response(status_code=204)


for path, fn in [
    ("/board", board),
    ("/forms/{id}", form_detail),
    ("/api-tasks/{id}/forms", api_forms),
    ("/forms", add_forms),
    ("/tasks/{id}/progress", progress),
    ("/tasks/{id}/reassign", reassign),
    ("/forms/{id}/api-tasks", register_api),
    ("/tasks/{id}/complete", complete),
    ("/forms/{id}/revise", revise),
    ("/api-tasks/{id}/reopen", reopen_api),
]:
    app.add_api_route(
        path, fn, methods=["GET" if fn in (board, form_detail, api_forms) else "POST"]
    )
    mcp.tool()(fn)
mcp.tool()(claim)
app.mount("/", mcp.streamable_http_app())
