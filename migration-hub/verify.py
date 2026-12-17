"""Run only against a fresh test schema. Never uses the operational DATABASE_URL."""

import asyncio, os, time, sys, socket, tempfile, subprocess
from concurrent.futures import ThreadPoolExecutor

for name in list(os.environ):
    if name.lower().endswith("_proxy"):
        os.environ.pop(name)
import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


def call(path, code=200, **body):
    r = client.post(path, json=body) if body else client.get(path)
    assert r.status_code == code, (path, r.status_code, r.text[:300])
    if code == 200:
        return r.json()


async def mcp_test():
    async with streamable_http_client(base + "/mcp") as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = await session.list_tools()
            assert len(tools.tools) == 11
            r = await session.call_tool(
                "claim",
                {
                    "data": dict(
                        actor="tester",
                        kinds=["C"],
                        vbRuntime=True,
                        browser=True,
                        taskId="F1-1-C",
                    )
                },
            )
            assert not r.isError and "F1-1-C" in str(r) and "form/F1" in str(r), r
            assert call("/forms/F1")["assignee"] == "tester"
            print("MCP tools and cross-protocol claim OK")


def exercise():
    def take(i, k="A", **more):
        return call("/tasks/claim", actor=i, kinds=[k], **more)

    take("admin", "PRECHECK")
    call(
        "/tasks/PRECHECK/complete",
        actor="admin",
        forms=[dict(id="F1", name="查詢")],
        evidence="plan",
    )

    assert call("/forms/F1")["branch"] is None

    def race(i):
        return client.post("/tasks/claim", json=dict(actor=str(i), kinds=["A"]))

    with ThreadPoolExecutor(10) as pool:
        results = list(pool.map(race, range(10)))
        assert sorted(x.status_code for x in results) == [200] + [204] * 9
        assert (
            next(r.json()["context"]["branch"] for r in results if r.status_code == 200)
            == "form/F1"
        )
        owner = next(r.json()["assignee"] for r in results if r.status_code == 200)
        call("/tasks/F1-1-A/reassign", actor="admin", to="alice", message="handover")
        call("/tasks/F1-1-A/progress", 409, actor=owner, message="stale")
        call(
            "/forms",
            actor="admin",
            forms=[dict(id="F2", name="退貨"), dict(id="F3", name="零相依")],
        )
        take("bob")
        take("carol")
        assert [f["branch"] for f in call("/board")["forms"]] == [
            "form/F1",
            "form/F2",
            "form/F3",
        ]
        call("/tasks/F3-1-A/reassign", actor="carol", message="return")
        assert call("/forms/F3")["branch"] == "form/F3"
        take("carol")
        call("/tasks/claim", 204, actor="dev", kinds=["B"])
        call("/tasks/F3-1-A/complete", 409, actor="carol", evidence="a")
        call("/tasks/F3-1-A/complete", actor="carol", evidence="a", apiIds=[])
        assert call("/forms/F3")["B"]["eligible"]

        def reg(i, method="Customer.Get(Int32)"):
            return call(
                f"/forms/F{i}/api-tasks",
                actor="alice" if i == 1 else "bob",
                analysisRevision=1,
                filePath="src/Customer.vb",
                namespace="ERP",
                method=method,
            )

        rows = list(pool.map(reg, [1, 2]))
        assert sum(r["created"] for r in rows) == 1
        a = rows[0]["apiTaskId"]
        assert reg(1, "CUSTOMER.get( Int32 )")["apiTaskId"] == a
        b = reg(2, "Customer.Get(String)")["apiTaskId"]
        assert a != b and set(call("/api-tasks/" + a + "/forms")["forms"]) == {
            "F1",
            "F2",
        }
    call("/tasks/F1-1-A/complete", actor="alice", apiIds=[a], evidence="a")
    assert not call("/forms/F1")["B"]["eligible"]
    for id in [a, b]:
        take("api", "API", taskId=id)
        call("/tasks/" + id + "/complete", actor="api", revision=1, evidence="contract")
    assert call("/forms/F1")["B"]["eligible"]
    assert not call("/forms/F2")["B"]["eligible"]
    call("/tasks/F2-1-A/complete", actor="bob", apiIds=[b, a], evidence="a")
    assert call("/forms/F2")["B"]["eligible"]
    take("dev", "B", taskId="F1-1-B")
    call("/tasks/F1-1-B/complete", actor="dev", evidence="implementation")
    call("/tasks/claim", 204, actor="dev", kinds=["C"])
    asyncio.run(mcp_test())
    call(
        "/tasks/F1-1-C/complete",
        actor="tester",
        evidence="test",
        cases=[
            dict(name=str(i), result="PASS" if i != 99 else "FAIL", critical=i == 99)
            for i in range(100)
        ],
    )
    assert call("/forms/F1")["confidence"] == 99
    call("/api-tasks/" + a + "/reopen", actor="admin", message="change")
    f = call("/forms/F1")
    assert f["confidence"] is None and not f["B"]["eligible"]
    call("/forms/F2/revise", actor="admin", message="new")
    assert call("/forms/F2")["branch"] == "form/F2"
    assert call("/api-tasks/" + a + "/forms")["forms"] == ["F1"]
    call(
        "/forms",
        actor="admin",
        forms=[dict(id="S%04d" % i, name="壓力測試") for i in range(500)],
    )
    assert call("/board?offset=500&limit=10")["totals"]["forms"] == 503
    assert len(call("/board")["forms"]) == 503
    print("503 forms loaded")
    print(
        "10-way race, ownership, deduplication, overloads, gates, revisions and scoring OK"
    )


with tempfile.TemporaryDirectory() as tmp:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    base = f"http://127.0.0.1:{port}"
    env = dict(
        os.environ,
        DATABASE_URL=os.getenv("HUB_TEST_URL", "sqlite:///" + tmp + "/test.db"),
        HUB_TOKENS="{}",
        HUB_HOSTS="127.0.0.1",
    )
    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "hub:app",
            "--port",
            str(port),
            "--log-level",
            "warning",
        ],
        env=env,
    )
    try:
        with httpx.Client(base_url=base, timeout=25) as client:
            for _ in range(100):
                try:
                    if client.get("/board").status_code == 200:
                        break
                except httpx.ConnectError:
                    pass
                if proc.poll() != None:
                    raise RuntimeError("startup failed")
                time.sleep(0.1)
            assert not call("/board")["forms"], "Use an empty test database"
            exercise()
    finally:
        proc.terminate()
        proc.wait()
