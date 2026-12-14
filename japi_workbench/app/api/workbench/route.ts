import { spawn } from "node:child_process";
import { existsSync } from "node:fs";
import { delimiter, resolve } from "node:path";
import { Readable } from "node:stream";
import { gitLabApiUrl, gitLabLocationGroups, type GitLabLocation } from "../../../lib/gitlab";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

const fileLimit = 4 * 1024 * 1024;
const noStore = { "Cache-Control": "no-store" };

function sameLoopbackOrigin(request: Request) {
  const origin = request.headers.get("origin");
  const host = request.headers.get("host");
  if (!origin || !host || request.headers.get("sec-fetch-site") === "cross-site") return false;
  try {
    const url = new URL(origin);
    return url.protocol === "http:" && ["127.0.0.1", "localhost", "[::1]"].includes(url.hostname)
      && origin === url.origin && url.host === host;
  } catch {
    return false;
  }
}

async function readText(body: ReadableStream<Uint8Array> | null, limit: number) {
  if (!body) return "";
  const reader = body.getReader();
  const decoder = new TextDecoder("utf-8", { fatal: true });
  let size = 0;
  let content = "";
  try {
    for (;;) {
      const { value, done } = await reader.read();
      if (done) return content + decoder.decode();
      size += value.byteLength;
      if (size > limit) throw new Error("檔案超過大小上限（cases.jsonl 為 4 MiB）。");
      content += decoder.decode(value, { stream: true });
    }
  } finally {
    await reader.cancel().catch(() => {});
  }
}

function json(data: object, status = 200) {
  return Response.json(data, { status, headers: noStore });
}

async function gitlabFile(input: Record<string, unknown>, signal: AbortSignal) {
  const { fileUrl, token, instance, project, ref, filePath } = input;
  if (typeof token !== "string") return json({ error: "無效的 GitLab PAT。" }, 400);
  let locations: Generator<GitLabLocation[]> | GitLabLocation[][];
  if (typeof fileUrl === "string" && fileUrl.trim()) {
    locations = gitLabLocationGroups(fileUrl);
  } else if (fileUrl === undefined && typeof instance === "string" && typeof project === "string"
    && typeof ref === "string" && typeof filePath === "string" && project.trim() && filePath.trim()) {
    locations = [[{ instance, project: project.trim(), ref: ref.trim(), filePath: filePath.trim() }]];
  } else {
    return json({ error: "請貼上 GitLab 檔案頁面或 Raw 的完整網址。" }, 400);
  }

  const options: RequestInit = {
    headers: token ? { "PRIVATE-TOKEN": token } : undefined,
    redirect: "manual",
    cache: "no-store",
    signal: AbortSignal.any([signal, AbortSignal.timeout(15_000)]),
  };
  const httpError = (status: number) =>
    json({ error: "GitLab 回傳 HTTP " + status + "。請檢查檔案連結及專案權限。" }, 502);

  try {
    for (const group of locations) {
      let projectFound = false;
      for (const location of group) {
        const url = gitLabApiUrl(location);
        const loopback = ["localhost", "127.0.0.1", "[::1]"].includes(url.hostname);
        if (token && url.protocol !== "https:" && !loopback) {
          return json({ error: "遠端 PAT 連線需要 HTTPS。" }, 400);
        }

        let upstream: Response;
        try {
          upstream = await fetch(url, options);
        } catch {
          return json({ error: "無法連線到指定的 GitLab。請檢查網址、憑證和網路。" }, 502);
        }
        if (upstream.ok) return json({ source: await readText(upstream.body, fileLimit), location });
        if (upstream.status !== 404) {
          await upstream.body?.cancel();
          return httpError(upstream.status);
        }
        const message = await readText(upstream.body, 4096).catch(() => "");
        if (/\b(?:Commit|Ref|Reference|Branch) Not Found\b/i.test(message)) {
          projectFound = true;
          continue;
        }
        if (projectFound || /\bFile Not Found\b/i.test(message)) return httpError(404);
        break;
      }
      if (projectFound) return httpError(404);
    }
    return httpError(404);
  } catch (error) {
    const message = error instanceof Error ? error.message : "";
    return json({ error: error instanceof TypeError || error instanceof URIError
      ? "請確認 GitLab 檔案連結，並確定檔案使用 UTF-8 編碼。"
      : message || "無法匯入 GitLab 案例。" }, 400);
  }
}

function workbenchStream(input: Record<string, unknown>, signal: AbortSignal) {
  const root = process.cwd();
  const skill = resolve(root, "..", "skills", "java-api-test-engineer");
  const venvPython = process.platform === "win32" ? ".venv/Scripts/python.exe" : ".venv/bin/python";
  const venvs = [resolve(root, venvPython), resolve(skill, venvPython)];
  const python = process.env.JAPI_PYTHON || venvs.find(existsSync) || "python3";
  const pythonPath = [skill, process.env.PYTHONPATH].filter(Boolean).join(delimiter);
  const child = spawn(python, ["-B", resolve(root, "backend.py")], {
    cwd: root,
    env: { ...process.env, PYTHONPATH: pythonPath },
    stdio: ["pipe", "pipe", "ignore"],
  });
  const abort = () => child.kill();
  signal.addEventListener("abort", abort, { once: true });
  if (signal.aborted) abort();

  const output = new Readable({ read() { child.stdout.resume(); }, destroy(error, callback) {
    abort();
    callback(error);
  } });
  child.stdin.on("error", () => {});
  child.stdout.on("data", (chunk) => {
    if (!output.push(chunk)) child.stdout.pause();
  });
  let spawnFailed = false;
  child.on("error", () => {
    spawnFailed = true;
    output.push(JSON.stringify({ type: "error", error: "無法啟動 Python，請檢查 python3 或 JAPI_PYTHON。" }) + "\n");
  });
  child.on("close", (code, interruption) => {
    signal.removeEventListener("abort", abort);
    if (code !== 0 && !interruption && !spawnFailed) {
      output.push(JSON.stringify({ type: "error", error: "japi 執行程序意外結束。" }) + "\n");
    }
    output.push(null);
  });
  child.stdin.end(JSON.stringify(input));
  return new Response(Readable.toWeb(output) as ReadableStream<Uint8Array>, {
    headers: { ...noStore, "Content-Type": "application/x-ndjson; charset=utf-8" },
  });
}

export async function POST(request: Request) {
  if (!sameLoopbackOrigin(request)) return json({ error: "請從本機工作台操作。" }, 403);
  if (request.headers.get("content-type")?.split(";")[0] !== "application/json") {
    return json({ error: "需要 application/json。" }, 415);
  }

  try {
    const input = JSON.parse(await readText(request.body, 32 * 1024 * 1024));
    if (input?.action === "gitlab") return await gitlabFile(input, request.signal);
    if (!["inspect", "run"].includes(input?.action) || typeof input.source !== "string") {
      return json({ error: "無效的操作或案例內容。" }, 400);
    }
    if (Buffer.byteLength(input.source, "utf8") > fileLimit) {
      return json({ error: "案例檔超過 4 MiB。" }, 413);
    }
    return workbenchStream(input, request.signal);
  } catch (error) {
    return json({ error: error instanceof SyntaxError ? "無效的 JSON。" : "無法讀取內容，請確認檔案大小與 UTF-8 編碼。" }, 400);
  }
}
