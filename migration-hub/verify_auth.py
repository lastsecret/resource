import os, tempfile, asyncio
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
import httpx
from secrets import token_hex
import json
from subprocess import Popen
import sys, socket, time

for k in list(os.environ):
    if k.lower().endswith("_proxy"):
        os.environ.pop(k)
key = token_hex(16)
headers = {"Authorization": "Bearer " + key}


async def test():
    async with httpx.AsyncClient(headers=headers) as web:
        async with streamable_http_client(base + "/mcp", http_client=web) as (r, w, _):
            async with ClientSession(r, w) as session:
                await session.initialize()
                for actor in ["other", "alice"]:
                    result = await session.call_tool(
                        "claim", {"data": {"actor": actor, "kinds": ["PRECHECK"]}}
                    )
                    assert result.isError == (actor != "alice"), str(result)


with tempfile.TemporaryDirectory() as tmp:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    base = f"http://127.0.0.1:{port}"
    env = dict(
        os.environ,
        DATABASE_URL="sqlite:///" + tmp + "/auth.db",
        HUB_TOKENS=json.dumps(dict(alice=key)),
        HUB_HOSTS="127.0.0.1",
    )
    proc = Popen(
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
        with httpx.Client(base_url=base) as c:
            for _ in range(100):
                try:
                    if c.get("/board").status_code == 401:
                        break
                except httpx.ConnectError:
                    pass
                time.sleep(0.1)
            assert c.get("/board").status_code == 401
            assert c.post("/mcp").status_code == 401
            assert c.get("/board", headers=headers).json()["user"] == "alice"
            asyncio.run(test())
            assert (
                c.get("/board", headers=headers).json()["precheck"]["assignee"]
                == "alice"
            )
            print("REST + MCP bearer identity OK")
    finally:
        proc.terminate()
        proc.wait()
