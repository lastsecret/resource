"""Local development launcher. Use --demo for an isolated sample database."""
import os, argparse
from pathlib import Path
import uvicorn

if __name__ == "__main__":
    os.chdir(Path(__file__).resolve().parent)
    parser = argparse.ArgumentParser()
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    if args.demo:
        os.environ["DATABASE_URL"] = "sqlite:///demo.db"
        os.environ["HUB_DEMO"] = "1"
        if not Path("demo.db").exists():
            import demo
    uvicorn.run("hub:app", host="127.0.0.1", port=args.port)
