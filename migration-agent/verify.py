"""Integration check against an isolated copy of Hub. No provider or public network."""

import json, os, sys, subprocess, tempfile, socket, time, shutil, argparse
from pathlib import Path
from unittest.mock import patch
import dispatch as d

parser = argparse.ArgumentParser()
parser.add_argument("hub", type=Path, help="Migration Hub project directory")
args = parser.parse_args()
assert (args.hub / "hub.py").is_file()
with tempfile.TemporaryDirectory() as name:
    tmp = Path(name)
    repo = tmp / "sample repo"
    repo.mkdir()
    d.git(repo, "init", "-q")
    d.git(
        repo,
        "-c",
        "user.name=Demo",
        "-c",
        "user.email=test@example.test",
        "commit",
        "-qm",
        "init",
        "--allow-empty",
    )
    root = tmp / "agent"
    shutil.copytree(
        d.ROOT,
        root,
        ignore=shutil.ignore_patterns(".local", ".git", ".venv", "__pycache__"),
    )
    d.ROOT = root
    d.LOCAL = root / ".local"
    d.CONFIG = d.LOCAL / "workstation.json"
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    config = dict(
        actor="Test",
        hub=f"http://127.0.0.1:{port}/mcp",
        repo=str(repo),
        vbSource=str(repo),
        kinds=["A", "B", "C"],
        jobs=2,
        profiles={
            "A": {"cli": "claude", "model": "sonnet"},
            "B": {"cli": "opencode", "model": "vendor/test"},
        },
    )
    d.save(tmp / "input.json", config)
    token = os.urandom(16).hex()
    os.environ["MIGRATION_HUB_TOKEN"] = token
    os.environ["NO_PROXY"] = "127.0.0.1,localhost"
    env = dict(
        os.environ,
        HUB_TOKENS=json.dumps({"Test": token}),
        HUB_HOSTS="127.0.0.1",
        HUB_ADMINS="Test",
        DATABASE_URL="sqlite:///" + (tmp / "test.db").as_posix(),
    )
    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "hub:app",
            "--app-dir",
            str(args.hub.resolve()),
            "--port",
            str(port),
            "--log-level",
            "error",
        ],
        env=env,
        stdout=subprocess.DEVNULL,
    )
    try:
        c = d.initialize(
            argparse.Namespace(config=str(tmp / "input.json"), action="init", cli=None)
        )
        for f in [".mcp.json", "opencode.json", ".local/workstation.json"]:
            assert token not in (root / f).read_text()
        for _ in range(100):
            try:
                h = d.Hub(c)
                break
            except OSError:
                time.sleep(0.1)
        else:
            raise RuntimeError("無法啟動中控")
        assert d.enabled(c) == ["A", "B"]
        assert not h.call("claim", data={"actor": "Test", "kinds": ["A"]})
        h.call(
            "add_forms",
            data=dict(
                actor="Test",
                forms=[dict(id="F001", name="查詢"), dict(id="F002", name="退貨")],
            ),
        )
        orig = subprocess.run
        which = shutil.which

        def mock_cli(argv, **kwargs):
            if argv[0] not in ("fake-claude", "fake-opencode"):
                return orig(argv, **kwargs)
            branch = d.git(kwargs["cwd"], "branch", "--show-current")
            fid = branch.split("/")[1]
            stage = "A" if argv[0] == "fake-claude" else "B"
            tid = fid + "-1-" + stage
            assert branch == "form/" + fid and tid + ".json" in " ".join(argv)
            if stage == "A":
                assert "--mcp-config" in argv and "sonnet" in argv
                if fid == "F001" and "-p" in argv:
                    return subprocess.CompletedProcess(argv, 2)
            else:
                assert "OPENCODE_CONFIG" in kwargs["env"] and "vendor/test" in argv
            d.Hub(c).call(
                "complete",
                id=tid,
                data=dict(actor="Test", evidence="simulation", apiIds=[]),
            )
            return subprocess.CompletedProcess(argv, 0)

        with patch.object(
            d.shutil,
            "which",
            side_effect=lambda x: (
                "fake-" + x if x in ["claude", "opencode"] else which(x)
            ),
        ), patch.object(d.subprocess, "run", side_effect=mock_cli):
            with d.concurrent.futures.ThreadPoolExecutor(2) as pool:
                codes = list(
                    pool.map(
                        lambda f: d.worker(c, True, f + "-1-A", False), ["F001", "F002"]
                    )
                )
            assert codes == [2, 0]
            assert d.worker(c, False, "F001-1-A", True) == 0
            assert d.worker(c, False, "F001-1-B", False) == 0
            assert d.worker(c, True, "F002-1-B", False) == 0
            assert not h.call(
                "claim",
                data=dict(actor="Test", kinds=["C"], browser=True, vbRuntime=False),
            )
            assert (
                d.git(repo, "worktree", "list", "--porcelain").count("worktree ") == 3
            )
        print(
            "PASS: native configs, MCP auth, empty queue, parallel worktrees, resume, B handoff, C filter"
        )
    finally:
        proc.terminate()
        proc.wait()
