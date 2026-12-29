"""End-to-end smoke test using the isolated --demo backend."""

import json, pathlib, subprocess, sys, os, time, io, zipfile, tempfile, urllib.request as u, http.cookiejar, socket


def run():
    with tempfile.TemporaryDirectory() as folder, socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        sock.close()
        base = f"http://127.0.0.1:{port}/"
        p = subprocess.Popen(
            [sys.executable, "main.py", "--demo", "--port", str(port), "--no-browser"],
            env=dict(os.environ, KLV_HOME=folder),
        )
        try:
            op = u.build_opener(
                u.ProxyHandler({}), u.HTTPCookieProcessor(http.cookiejar.CookieJar())
            )
            for _ in range(100):
                try:
                    op.open(base, timeout=1).read()
                    break
                except OSError:
                    time.sleep(0.1)

            def get(s, data=None, method=None):
                body = (
                    data
                    if isinstance(data, bytes) or data is None
                    else json.dumps(data).encode()
                )
                r = op.open(
                    u.Request(
                        base + "api/" + s,
                        body,
                        {"Content-Type": "application/json"},
                        method=method,
                    ),
                    timeout=10,
                ).read()
                return r if "export" in s else json.loads(r)

            ctx = get("contexts")["current"]
            ns = get("namespaces?context=" + ctx)[0]
            rows = get("pods?context=" + ctx + "&ns=" + ns)
            options = dict(context=ctx, ns=ns, keys=[r["key"] for r in rows])
            k = get(
                "start",
                dict(
                    options,
                    start="2026-12-28T18:00:00+08:00",
                    end="2026-12-28T18:00:03+08:00",
                ),
            )["id"]

            def done():
                for _ in range(100):
                    if get("history")[0]["state"] != "擷取中":
                        return
                    time.sleep(0.1)
                raise AssertionError("timeout")

            done()
            assert get(k + "/logs")["total"] == 12
            assert get(k + "/logs?tr=abc123&chart=true")["total"] == 12
            assert get(k + "/logs?tr=abc124")["total"] == 0
            f = get(k + "/logs?q=Payment.java")
            assert f["total"] == 1
            assert (
                "SocketTimeoutException"
                in get(k + "/detail/" + str(f["rows"][0]["id"]))["raw"]
            )
            buf = get(k + "/export?lvl=ERROR")
            assert len(zipfile.ZipFile(io.BytesIO(buf)).namelist()) == 7
            m = get("import", buf)
            assert m["count"] == 3
            get(m["id"], method="DELETE")
            live = get("start", dict(options, live=True, minutes=0, duration=0))["id"]
            time.sleep(4)
            assert get(live + "/logs")["total"] >= 4
            get(live + "/stop", {})
            done()
            assert get("history")[0]["state"] == "已停止"
            print("PASS range / trace / stack / ZIP / import / delete / live / stop")
        finally:
            p.terminate()
            p.wait(timeout=10)


if __name__ == "__main__":
    run()
