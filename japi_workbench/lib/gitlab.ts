export type GitLabLocation = { instance: string; project: string; ref: string; filePath: string };

function httpUrl(value: string): URL {
  const url = new URL(value.trim());
  if (!["https:", "http:"].includes(url.protocol) || url.username || url.password) {
    throw new Error("GitLab 連結需使用 HTTP(S)，且不可包含帳號或密碼。");
  }
  return url;
}

function segments(path: string): string[] {
  const parts = path.split("/").map(part => decodeURIComponent(part));
  if (parts.some(part => !part || /[\u0000-\u001f\u007f]/.test(part) || part.split("/").some(piece => piece === "." || piece === ".."))) {
    throw new Error("GitLab 連結的檔案路徑不完整。");
  }
  return parts;
}

export function gitLabApiUrl(location: GitLabLocation): URL {
  const url = httpUrl(location.instance);
  if (url.search || url.hash) throw new Error("GitLab 基礎網址不可包含查詢參數或片段。");
  url.pathname = url.pathname.replace(/\/+$/, "") + "/api/v4/projects/"
    + encodeURIComponent(location.project) + "/repository/files/" + encodeURIComponent(location.filePath) + "/raw";
  url.searchParams.set("ref", location.ref || "HEAD");
  return url;
}

export function* gitLabLocationGroups(fileUrl: string): Generator<GitLabLocation[]> {
  const url = httpUrl(fileUrl);
  const api = url.pathname.match(/^(.*?)\/api\/v4\/projects\/([^/]+)\/repository\/files\/([^/]+)\/raw$/);
  if (api) {
    yield [{
      instance: url.origin + api[1], project: segments(api[2])[0],
      filePath: segments(api[3])[0], ref: url.searchParams.get("ref")?.trim() || "HEAD",
    }];
    return;
  }

  const web = url.pathname.match(/^\/(.+?)\/-\/(?:blob|raw)\/(.+)$/);
  if (!web) throw new Error("請貼上 GitLab 檔案頁面或 Raw 的完整網址。");
  const projectParts = segments(web[1]);
  const fileParts = segments(web[2]);
  if (projectParts.length < 2 || fileParts.length < 2) {
    throw new Error("GitLab 連結需包含專案、版本及檔案路徑。預設分支可用 HEAD。");
  }

  const refType = url.searchParams.get("ref_type");
  const refPrefix = refType === "heads" || refType === "tags" ? "refs/" + refType + "/" : "";
  const fixedRef = fileParts[0] === "HEAD" || /^(?:[a-f0-9]{40}|[a-f0-9]{64})$/i.test(fileParts[0]);
  const boundaries = [1];
  // Unencoded slashes in a branch are indistinguishable from file
  // separators. Try alternate splits only when GitLab cannot resolve a ref.
  if (!fixedRef && !fileParts[0].includes("/")) {
    for (let index = fileParts.length - 1; index > 1; index--) boundaries.push(index);
  }

  // GitLab can be installed under a relative URL such as /gitlab.
  const pathParts = web[1].split("/");
  for (let depth = 0; depth <= projectParts.length - 2; depth++) {
    const basePath = pathParts.slice(0, depth).join("/");
    const instance = url.origin + (basePath ? "/" + basePath : "");
    const project = projectParts.slice(depth).join("/");
    yield boundaries.map(boundary => {
      const ref = fileParts.slice(0, boundary).join("/");
      return {
        instance, project, ref: fixedRef || ref.startsWith("refs/") ? ref : refPrefix + ref,
        filePath: fileParts.slice(boundary).join("/"),
      };
    });
  }
}
