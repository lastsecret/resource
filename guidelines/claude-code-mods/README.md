# Claude Code CLI Mods 開發指南

給要從需求建立、修改或審查 Mod 的 AI Agent。查核日期 2026-12-21。範例以 Anthropic 公開的 [2.1.353 同版原始碼快照](https://github.com/anthropics/claude-code/blob/1f121d9cf2ba4c044b5376c8e062e8bc9fa6ac74/CHANGELOG.md) 與 [型別宣告](https://github.com/anthropics/claude-code/blob/1f121d9cf2ba4c044b5376c8e062e8bc9fa6ac74/mods/types/claude-code.d.ts) 為準。CLI 自 2.1.287 預設啟用 Mods，後續版本持續新增事件與欄位。**實作以目標機器產生的型別和測試結果為準。**

Mod 是由 Claude Code 載入的 plugin，透過 JS 或 TS 函式處理事件。基本 Mod 只需三個檔案就能啟動。若只拿到這份 Markdown，第 2 節含完整程式，第 7 節含可儲存的測試。若有整份 repo，可直接複製 [read-meter](./read-meter/)。

[完整範例](#2-從零建立可載入的-mod) · [事件鏈](#3-事件鏈與回傳契約) · [實作片段](#4-可組合的實作片段) · [API 速查](#5-常用-mods-api-速查) · [狀態](#6-設定與狀態管理) · [測試](#7-自動化測試與驗收) · [除錯與發布](#8-除錯限制與發布) · [AI 任務模板](#9-可直接交給-ai-的任務模板)

## 1. AI 收到需求後的執行順序

1. **定義行為。** 寫下觸發條件、要處理和略過的對象、輸出給誰、是否有副作用、失敗時放行或拒絕。指定作用域是主對話、子代理或兩者。確認要支援互動終端機、`claude -p` 或兩者。
2. **選擇介面。** 依下表選事件。先選一條可測的流程，列出預期的 `hooks`、`calls` 與驗收結果。
3. **確認環境。** 執行 `claude --version`。在既有專案先讀 manifest、入口、測試與本機型別。新專案先建立第 2 節的三檔骨架，再用 `--plugin-dir` 互動載入以取得型別。
4. **實作。** 每個事件只註冊所需的 matcher。未命中時保留原行為。把資料處理寫成純函式，把 UI、I/O、模型呼叫與權限決策放在清楚的事件邊界。
5. **交付。** 跑第 7 節的檢查，回報版本、檔案、啟動命令、測試通過數與未實測項目。缺 CLI 或型別時標明限制，別自行創造 API。

| 需求 | 首選入口 | 產出 |
| --- | --- | --- |
| 只給 Claude 工作步驟、範本 | Skill | `SKILL.md` |
| 固定時點執行既有腳本或 HTTP 檢查 | settings hook | 如 `PreToolUse`，用設定檔接外部程序 |
| 讓多種客戶端共用外部服務 | MCP server | 工具與 schema，Mod 可透過 `$.mcp.call` 使用 |
| 使用者輸入斜線指令 | `session.start` + `command.run` | 註冊名稱、解析參數、回文字或開面板 |
| 觀察或更改工具呼叫 | `tool.call` | 篩選工具、檢查參數、保留結果 |
| 依執行狀態收緊權限 | `tool.check` | `allow / ask / deny` 決策 |
| 提供模型專用工具 | `$.tool.register` + `tool.call` | JSON Schema 與完整工具名稱 |
| 加入上下文、追蹤 token | `prompt.submit`、`turn.step` | 保留原文、串流與最終結果 |
| 顯示狀態、面板與按鈕 | `ui.render` + `$.ui` | 元件樹、互動、重繪與純文字備援 |

### 如何查 API，不靠猜測

互動載入後在 **plugin 根目錄** 檢查 `.claude-plugin/types/`。`claude-code/index.d.ts` 有核心 API 和測試介面，`claude-code-tools/index.d.ts` 描述內建工具，`claude-code-mcp/index.d.ts` 依連線中的 MCP 工具更新。依賴的 plugin 也可提供型別。CLI 可建立延伸產生設定的 `tsconfig.json`，已有自訂設定時先檢查繼承關係。不要手改產生檔。

```bash
# 在 plugin 根目錄執行。沒有 rg 時用編輯器搜尋相同字串
rg -n "'tool.call'|ToolCallInput|ToolCallResult|type Next<" .claude-plugin/types/claude-code/index.d.ts
rg -n "CoreEngineInterface|AbovePrompt:|ButtonProps|MountTarget" .claude-plugin/types/claude-code/index.d.ts
```

PowerShell 可用 `Select-String -Path .claude-plugin/types/claude-code/index.d.ts -SimpleMatch -Pattern 'ToolCallInput','ToolCallResult','CoreEngineInterface'`。

| 想知道什麼 | 在型別中依序找 |
| --- | --- |
| `on` 能接哪些事件、`e` 與回傳格式 | `EventOf` → `EngineEventOf` / `ClassicEventOf` / `OpEventOf`，再查 `ResultOf`、`EngineResultOf`、`OpValueOf` |
| `$` 能做什麼 | `CoreEngineInterface` → namespace，如 `mcp: {` → 方法和回傳型別。另查 `EngineInterface` 的擴充 |
| API 呼叫與同名事件有何差異 | 對照 `EventCalls`、`Args`、`OpEventResult`。呼叫端可能只給部分參數，事件端由引擎補齊 |
| UI 允許的屬性、測試資料 | `RenderPropsOf` → 站點名稱 → `Elements` / `TextProps` 等。測試查 `claude-code/testing` 的 `Engine`、`MountTarget`、`Matchers` |

## 2. 從零建立可載入的 Mod

範例只統計本模組收到且下游已回覆的 `Read`。成功、工具錯誤和拒絕分開累加，主對話與子代理共用計數。相同檔案讀兩次算兩次。沒有讀取 prompt、保存路徑、發出網路請求或呼叫額外模型。這個數字無法證明磁碟真的被讀取，其他 Mod 也可能代答。

以下路徑相對於本指南。macOS / Linux 可用 `mkdir -p read-meter/.claude-plugin read-meter/hooks read-meter/tests`。PowerShell 可用 `New-Item -ItemType Directory -Force -Path read-meter/.claude-plugin,read-meter/hooks,read-meter/tests`。

**[read-meter/.claude-plugin/plugin.json](./read-meter/.claude-plugin/plugin.json)**

```json
{
  "name": "read-meter",
  "version": "0.1.0",
  "description": "顯示 Read 工具的成功、錯誤與拒絕次數，提供 /read-meter 查詢和歸零。"
}
```

**[read-meter/hooks/hooks.json](./read-meter/hooks/hooks.json)**

```json
{
  "modules": ["./register.ts"]
}
```

`modules` 放一個相對於 **hooks.json 所在目錄** 的入口路徑。`hooks/` 與 `.claude-plugin/` 同層。可在同一 JSON 用另一個 `hooks` 欄位設定傳統 hooks。入口可用 `.js`、`.ts` 或 `.tsx` 等格式，均採 ES modules。一般 Mod 不需 npm 安裝、打包或啟動獨立服務。

**[read-meter/hooks/register.ts](./read-meter/hooks/register.ts)**

```ts
import type { On } from 'claude-code'

function empty() {
  return { ok: 0, error: 0, denied: 0 }
}

let counts = empty()

function summary() {
  return 'Read  ok=' + counts.ok + '  error=' + counts.error + '  denied=' + counts.denied
}

export function register(on: On) {
  on('session.start', async ($, e, next) => {
    await $.command.register({
      name: 'read-meter',
      description: '顯示 Read 結果統計，傳入 reset 可歸零',
      argumentHint: '[reset]'
    })
    return next(e)
  })

  on('tool.call', { tool: 'Read' }, async ($, e, next) => {
    const result = await next(e)
    if (result.deny !== undefined) counts.denied += 1
    else if (result.isError) counts.error += 1
    else counts.ok += 1
    $.ui.invalidate('ui.render')
    return result
  })

  on('command.run', { command: 'read-meter' }, async ($, e) => {
    const arg = e.args.trim()
    if (arg === 'reset') {
      counts = empty()
      $.ui.invalidate('ui.render')
    } else if (arg !== '') {
      return { text: '用法 /read-meter [reset]', exitCode: 2 }
    }
    return { text: summary() }
  })

  on('ui.render', { component: 'AbovePrompt' }, async ($, e, next) => {
    const line = summary()
    if (e.props.hasSurvey || e.props.bodyColumns < line.length) return next(e)
    const { Text } = $.ui.resolve(e)
    return Text({ children: [line] })
  })
}
```

以下命令從本指南所在目錄執行。互動模式下用 `/plugin` 查看已載入的 Mod，輸入 `/read-meter`，請 Claude 用 Read 讀一個允許讀取的檔案，再查一次。執行 `/read-meter reset` 後三項應為零。

```bash
claude plugin validate ./read-meter
claude --plugin-dir ./read-meter
```

```bash
# 另開一個全新的非互動程序，三個計數均應為 0
claude -p "/read-meter" --plugin-dir ./read-meter
```

這個範例的計數存在模組變數。互動開發時修改程式會觸發重載，重新執行 `register` 和 `session.start`，計數歸零。`-p` 會執行 hooks，但不會繪製終端機 UI。複製改名時，同步修改 manifest、指令註冊、matcher、測試的 plugin 名與預期文字。

## 3. 事件鏈與回傳契約

`register(on, options)` 在模組載入時宣告處理函式。`options` 是 manifest 的 `userConfig` 加上預設值。`on('事件', 可選的 matcher, handler)` 會回傳 registration，可附加 `.catch(...)`。一般 handler 收到下列三個值。

| 參數 | 代表的資料 | 實作原則 |
| --- | --- | --- |
| `$` | 當次呼叫可使用的 Mods API | 寫完整的 `$.namespace.method(...)`。不要快取或解構 `$`、`$.ui` |
| `e` | 事件輸入，巢狀內容也唯讀 | 需要修改時建立副本，保留不認識的欄位。部分欄位由引擎鎖定 |
| `next` | 後續 Mod 與引擎的處理函式 | 一般事件預設只呼叫一次。`next.event` 辨認事件，`next.origin` 辨認來源，`next.signal` 表示取消 |

| 意圖 | 寫法 | 效果 |
| --- | --- | --- |
| 旁聽 | `return next(e)` | 保留後續行為 |
| 改輸入 | `return next({ ...e, text: value })` | 適用於允許修改 `text` 的事件 |
| 讀取下游結果 | `const r = await next(e)`，處理後 `return r` | 保留錯誤、拒絕與附加資料 |
| 代答 | 直接回傳該事件的合法結果 | 後續處理不執行。錯用會吞掉原功能 |
| 轉送串流 | `async function*` 中 `return yield* next(e)` | 同時保留每一段輸出與 generator 結束值 |

在同一個模組內按 `on` 的註冊順序進入，結果反向傳回。若 A 包住 B，順序是 A 前處理 → B 前處理 → 引擎 → B 後處理 → A 後處理。組織 guard、受管 plugin、相依性及 `prependPlugins`、`appendPlugins` 會影響實際順序。前一層直接代答時，下一層看不到事件。

### 工具呼叫的三個位置

| 事件 | 時機 | 輸入範例 | 可以回傳 |
| --- | --- | --- | --- |
| `tool.call` | 一般權限處理前 | `e.tool`、`e.command`、`e.file_path`，依工具縮小型別 | `next(e)`、`{ deny: reason }`、`{ result }`、`{ isError: true, result }` |
| `tool.check` | 既有 `PreToolUse` 後，詢問使用者前 | `e.tool`、`e.input`、可選的 `e.isReadOnly` | `next(e)` 取得原決策，或 `{ decision: 'deny', reason }` 等決策 |
| `tool.run` | 已獲准，即將執行 | 與 `tool.call` 同形，參數已鎖定 | 轉交一次或直接回應。拒絕時不會進入此事件，先查本機是否支援 |

受管設定的 `PreToolUse` 可以早於第一個 `tool.call` 擋下請求。其他一般 `PreToolUse` 在 `tool.call` 轉交引擎後執行。`tool.check` 只回覆權限決策。`tool.call` 的 `next(e)` 則可能已經寫檔或執行指令。此時回傳 `deny` 只會隱藏結果，無法回滾副作用。不要用第二次 `next(e)` 取得同一結果。`tool.call` 可能重做操作，`tool.run` 會拒絕第二次執行。

### 靜態分析限制

- 使用具名匯出 `export function register(on: On)`。事件名稱用字串常值。matcher 各欄位皆須命中，單一欄位可用值、陣列或正規表示式，如 `{ tool: ['Edit', 'Write'] }`、`{ tool: /^mcp__github__/ }`。
- 一個事件加同一組 matcher 只註冊一次。多個功能共用 `session.start` 時合併內容。不要在 `register` 中另宣告同名的 `on`。
- 禁用 `require`、動態 `import()`、任意 npm 套件、`node:fs`、DOM、`process.env` 與全域 `setTimeout`。使用靜態相對匯入且不可離開 plugin 根目錄。正式程式可從 `claude-code` 引入型別與支援的 helper，測試使用 `claude-code/testing`。
- `const ui = $.ui`、`$[name].get()` 無法通過靜態分析。`const { Text } = $.ui.resolve(e)` 合法，因為解構的是方法的回傳值。要傳 `$` 給 helper 時優先用同檔頂層具名函式。跨檔 helper 需 2.1.299 以上且以 `function` 宣告。
- Hook 拋錯、逾時或回傳形狀錯誤，預設可能被略過。未呼叫 `next` 時會繼續往下走，`next` 已完成時保留原結果。要把檢查失敗視為拒絕時，參考下一節的 registration `.catch`。

### 其他擴充點

- 若需要處理檔案讀取等 API 操作，先確認它在 `OpEventOf` 中。以 `fs.read` 為例，呼叫端 `await $.fs.read(path)` 預期拿到內容，攔截端 `on('fs.read', ...)` 則轉交 `next(e)` 或回傳 `{ value }` / `{ deny }`。檢查 `next.origin.plugin` 和 `next.origin.tier`，避免誤擋引擎或其他 Mod。
- 如果其他 Mod 要使用你新增的 API，查 `engine.create` 與 `EngineInterface`。在此事件先取得 `await next(e)`，保留既有 namespace 並回傳擴充後的介面。另以自有 `types/index.d.ts` 宣告新增方法，呼叫端在 manifest 宣告依賴。此事件中的 `$` 有特殊限制，先查 `NoEngineInterface` 與官方內建 telemetry 範例。
- 動態修改提示或工具規格時先評估快取成本。2.1.321 起若要在既有對話更新 `prompt.section` 或 `tool.describe`，可用相應的 `$.ui.invalidate(...)` 觸發重算，並在事件結果加 `breakPromptCache: true`。2.1.331 起 `tool.offer` 也支援。頻繁變動的數字宜放在 UI。

## 4. 可組合的實作片段

以下 `ts` 片段各自放入 `register(on: On)`。沒有特別說明時，與第 2 節共用同樣的三檔結構。整合時合併重複的 `session.start`。含 `command.run` 的片段，務必在 `session.start` 內以 `await $.command.register({ name: '名稱', description: '用途' })` 註冊對應指令，名稱不含 `/`。

### 4.1 只對指定 prompt 補上下文

```ts
on('prompt.submit', async ($, e, next) => {
  if (e.command || !e.text.startsWith('[review]')) return next(e)
  return next({
    ...e,
    context: [...(e.context ?? []), '審查時附上檔案位置與重現步驟。']
  })
})
```

`context` 只補充給模型。要讓畫面上的純文字一併改變，改寫 `text`。要阻止送出，必須在呼叫 `next` 前回傳 `{ drop: '原因' }`。修改斜線指令參數用 `command.run` 的 `e.args`。系統提示段落、初始上下文與 Skill 本文分別查 `prompt.section`、`prompt.context`、`skill.prompt`。

### 4.2 以互動確認保護特定操作

這個例子只處理 Write 工具的 `.sql` 檔案。若需求涵蓋 Edit、shell、MCP 或檔案系統操作，必須分別設計。單一 matcher 無法作為完整的寫入管制。

```ts
on('tool.call', { tool: 'Write' }, async ($, e, next) => {
  if (typeof e.file_path !== 'string' || !/\.sql$/i.test(e.file_path)) return next(e)
  const answer = await $.ui.ask('允許這次寫入 SQL 檔案嗎？', ['取消', '繼續'])
  if (answer !== '繼續') return { deny: '使用者未確認 SQL 寫入。' }
  return next(e)
}).catch(async ($, e, next) => {
  if (next.called) return next(e)
  return { deny: '無法完成 SQL 寫入確認，已停止操作。' }
})
```

關閉問題或 `-p` 無人可回答時，`$.ui.ask` 可能 reject。此處由 registration 的 `.catch` 處理，`next.called` 為真時，該錯誤處理器的 `next(e)` 會取回先前結果。使用者按「繼續」仍要經過正常權限流程。若 `.catch` 本身也失敗，guard 仍可能被略過。強制政策應搭配受管設定及伺服器端限制。

### 4.3 保留既有拒絕，對特定工具要求確認

```ts
on('tool.check', { tool: 'mcp__tracker__update' }, async ($, e, next) => {
  const baseline = await next(e)
  if (baseline.decision !== 'allow') return baseline
  return { decision: 'ask', reason: '這次操作會更新工單。' }
}).catch(() => ({ decision: 'deny', reason: '工單權限檢查失敗。' }))
```

請替換為實際的完整工具名。`e.input` 需先縮小型別再讀欄位。`isReadOnly` 通常是 `true` 或缺欄位，不能用 `{ isReadOnly: false }` 捕捉所有寫入，更不能僅憑此欄位自動允許。

### 4.4 讓模型呼叫新工具

以下附加在 `read-meter` 中，查詢目前錯誤總數。`tool.register` 使用短名，matcher 使用 `mcp__<plugin-name>__<tool-name>`。改名時兩邊同步。新工具只讀模組內數字。若實作有外部副作用，應納入權限流程與額外確認，避免在 `tool.call` 直接代答時跳過原本的權限提示。

```ts
// 合併進原本的 session.start，避免註冊兩次
on('session.start', async ($, e, next) => {
  await $.tool.register({
    name: 'failures',
    description: '取得本次載入以來的 Read 錯誤與拒絕總數',
    inputSchema: { type: 'object', properties: {}, additionalProperties: false },
    isReadOnly: true
  })
  return next(e)
})

on('tool.call', { tool: 'mcp__read-meter__failures' }, async () => {
  return { result: String(counts.error + counts.denied) }
})
```

有參數時在 `inputSchema.properties`、`required` 定義，再於 hook 檢查輸入。`tool.call` 的工具參數攤平在 `e` 上。若代答內建工具，`result` 需符合該工具的結果型別。可用 `await $.tool.list()` 核對名稱。若新增工具預設延後載入，可按需求評估 `isDeferred: false` 的 token 成本。

### 4.5 監測每次模型請求的快取用量

```ts
on('turn.step', async function* ($, e, next) {
  const r = yield* next(e)
  if (!e.agentId && r.usage) {
    $.ui.log('cache read=' + r.usage.cache_read_input_tokens
      + ' write=' + r.usage.cache_creation_input_tokens, { to: 'debug' })
  }
  return r
})
```

一次 `turn.start` 到 `turn.complete` 之間可能有多個 step。使用 `e.turnId` 關聯，`e.agentId` 區分子代理。若已經按 step 加總，不要再加整個 turn 的 usage。`turn.complete` 也會在中斷時觸發，需檢查 `reason` 與 `isAborted`。模型服務端執行的工具可查 `r.serverToolUses`，未必觸發本機 `tool.call`。

### 4.6 開啟互動面板

先註冊 `read-panel` 指令。下例重用第 2 節的 `summary()`、`counts` 與 `empty()`。開啟面板與繪製內容是兩次事件，`id` 要與 `requestId` 一致。

```ts
on('command.run', { command: 'read-panel' }, async ($) => {
  if (!(await $.session.surfaces()).includes('terminal')) return { text: summary() }
  const pane = await $.ui.open({
    id: 'read-stats', title: 'Read', focus: true, closeOnEscape: true
  })
  return pane.isPlaced ? {} : { text: summary() }
})

on('ui.render', { component: 'Pane' }, async ($, e, next) => {
  if (e.requestId !== 'read-stats' || e.surface !== 'terminal') return next(e)
  const { Box, Button, Text } = $.ui.resolve(e)
  return Box({
    flexDirection: 'column',
    children: [
      Text({ children: [summary()] }),
      Button({
        key: 'reset-read', label: '歸零',
        onPress: () => {
          counts = empty()
          $.ui.invalidate('ui.render')
        }
      })
    ]
  })
})
```

`ui.render` 讀取快照並建立元件樹。將網路、檔案、計時器和寫入移至其他事件或按鈕回呼。互動元件使用穩定且不重複的 `key`。`e.props.bodyColumns` 決定可用寬度，`e.viewport` 在視窗尚未量測時可缺省。`AbovePrompt` 自 2.1.323 起各 Mod 各有一列。`BesidePrompt` 在終端機需要 2.1.331 以上和全螢幕模式。修改既有元件時，先確認是否需保留 `await next(e)` 所畫的原內容。

## 5. 常用 Mods API 速查

下表是呼叫端用法。除同步 UI 方法及計時器外，通常要 `await`。串流方法依型別消費 generator。**方法存在不代表目前 session 有權呼叫**，其結果也可能被前面的 Mod 改寫或拒絕。

| API | 用法與回傳重點 |
| --- | --- |
| `$.plugin` | `$.plugin.name` 與 `$.plugin.root` 是屬性。讀 plugin 自帶檔案用根目錄組路徑 |
| `$.command` | `list()`、`register({ name, description, argumentHint })`、`run({ command, args })`。`command.run` 直接回 `{ text }` 時通常模型也能讀到。只開 UI 可回 `{}` |
| `$.tool` | `list()`、`register(spec)`、`call({ tool: 'Read', file_path: 'README.md' })`、`check({ tool: 'Read', input: { file_path: 'README.md' } })`。先分清楚執行與查詢決策 |
| `$.ui` | `log(text)` 加入人看的紀錄，`status(text)` 更新狀態，`toast(text)` 短通知，`ask(question, choices)` 等回答。`open({ id })`、`close({ id })`、`panes()` 管面板，`resolve(e)` 取元件，`invalidate('ui.render')` 要求重繪 |
| `$.session` | `cwd()`、`root()`、`repo()`、`id()`、`model()`、`version()`、`surfaces()`。`usage()` 可查 `context.tokens`、`context.window`、`context.percent` 及可選的 `promptCache`。`messages()` 可能含敏感資訊 |
| `$.prompt`、`$.turn` | `read()` 讀輸入框。`fill({ text })` 填入，`submit({ text })` 送出，可能回 `{ drop }`。`$.turn.abort` 的目標參數查 `OpEventOf['turn.abort']` |
| `$.model` | `complete({ model, prompt })` 發獨立請求，`fork({ prompt })` 帶當前對話，`classify(text, labels)` 可能回 `undefined`，`stream(...)` 串流。均需考慮模型可用性與額外費用 |
| `$.agent` | `register({ name, description, prompt })` 建立代理類型，`spawn({ subagentType, model, prompt })` 啟動，`list()` 查狀態，`limits()` 查限制。`call({ tool, input, agentId })` 在代理環境執行工具 |
| `$.mcp` | `connect(server)`、`call(server, tool, args)`。分開傳 server 名與工具短名，回傳 `isError`、`content`、可選的 `structuredContent` |
| `$.fs` | `exists(path)`、`stat(path)`、`list(path)`、`read(path)`、`write(path, text)`。相對路徑以當前 session 或子代理的 cwd 解析。`write` 直接覆寫，沒有原子性保證 |
| `$.process` | `run(argv, { timeoutMs })` 無 shell，回 `exitCode/stdout/stderr`。`spawn({ argv })` 串流。2.1.336 起可用 `open({ argv })` 配合 token 做 `send/read/end/signal/close` |
| `$.http` | `fetch(url, init)` 回 `{ ok, status, headers, text }`，`text` 已是字串。`stream` 處理串流。檢查狀態、內容長度與回傳結構 |
| `$.clock` | `await $.clock.now()`、`await $.clock.sleep(ms)`。`after(ms, fn)`、`every(ms, fn)` 直接回 timer，呼叫 `timer.cancel()` 停止 |
| `$.settings`、`$.config`、`$.env` | `settings.read({ source: 'project', key: 'permissions' })` 讀單一來源的頂層鍵，`settings.read()` 讀合併值。`config.list()` 列選項。`env.get('CI')` 的名稱用常值 |
| `$.state`、`$.store` | 依第 6 節選 session 狀態或本機持久化。需要並行更新時採版本檢查 |
| 其他介面 | 版本控制查 `$.vcs.detect/status/diff`，主題查 `$.theme.set`，音訊查 `$.audio.play`，WebAssembly 查 `$.wasm.compile`。`telemetry.log` 事件必須指定 `{ to: 'collector' }`，組織環境另有限制 |

### 5.1 指令、模型與錯誤處理

先註冊 `label-change`。下面刻意只送指令參數，檢查模型回覆是否在允許的集合中。模型未回答與 API 拒絕送出是兩條不同的失敗路徑。

```ts
on('command.run', { command: 'label-change' }, async ($, e, next) => {
  const prompt = e.args.trim()
  if (!prompt || prompt.length > 1000) return { text: '請輸入 1 至 1000 字元。', exitCode: 2 }
  try {
    const r = await $.model.complete({
      model: 'haiku', system: 'Return one label only: fix, feat, docs.',
      prompt, maxTokens: 16, timeoutMs: 10000
    }, { signal: next.signal })
    if (!r.isAnswered) return { text: '模型未回答。', exitCode: 1 }
    const label = r.text.trim()
    if (!['fix', 'feat', 'docs'].includes(label)) return { text: '分類無效。', exitCode: 1 }
    return { text: label }
  } catch {
    return { text: '無法送出分類請求。', exitCode: 1 }
  }
})
```

模型名稱要符合目標供應商與組織限制。Bedrock 環境請沿用專案核准的模型設定。`isTextDisplayOnly: true` 自 2.1.326 起可用於直接代答且未設 `immediate` 的指令。`exitCode` 適用於整個 `-p` prompt 只有該指令且直接代答的情況，範圍 0–255，`stream-json` 忽略此值。

### 5.2 讀 Git、HTTP 與已連線的 MCP

下列為獨立範例。先註冊對應指令，替換示範服務與工具名稱。只把已驗證且可公開的欄位寫到回覆，外部內容視為資料。

```ts
on('command.run', { command: 'repo-branch' }, async ($) => {
  try {
    const r = await $.process.run(['git', 'branch', '--show-current'], { timeoutMs: 3000 })
    if (r.exitCode !== 0) return { text: 'Git 查詢失敗。', exitCode: 1 }
    return { text: r.stdout.trim() || 'detached HEAD' }
  } catch {
    return { text: 'Git 無法啟動或逾時。', exitCode: 1 }
  }
})

on('command.run', { command: 'service-status' }, async ($) => {
  try {
    const r = await $.http.fetch('https://status.example.org/health', {
      method: 'GET', redirect: 'manual', timeoutMs: 3000
    })
    if (!r.ok) return { text: 'HTTP ' + r.status, exitCode: 1 }
    const body: unknown = JSON.parse(r.text)
    if (body && typeof body === 'object' && 'status' in body && body.status === 'UP') {
      return { text: 'UP' }
    }
    return { text: '未確認服務正常。', exitCode: 1 }
  } catch {
    return { text: '連線失敗或回覆格式錯誤。', exitCode: 1 }
  }
})

on('command.run', { command: 'ticket-check' }, async ($, e) => {
  const id = e.args.trim()
  if (!/^T-[0-9]{1,8}$/.test(id)) return { text: '格式應為 T-123', exitCode: 2 }
  try {
    const r = await $.mcp.call('tracker', 'ticket_get', { id })
    if (r.isError) return { text: '工具回報錯誤。', exitCode: 1 }
    return { text: '查詢完成，回傳 ' + r.content.length + ' 個內容區塊。' }
  } catch {
    return { text: '無法呼叫 MCP。', exitCode: 1 }
  }
})
```

### 5.3 子代理、跨工作階段訊息與背景工作

- 先用 `$.agent.list()` 確認執行中的代理，使用 `await $.agent.spawn({ subagentType: 'Explore', model: 'haiku', prompt: '僅列出測試目錄' })` 時換成目標環境可用的類型與模型。檢查 `deny` 和 `agentId`。啟動成功只得到識別資訊，最終結果可在 `agent.report` 依 `e.agentId`、`e.status`、`e.text` 關聯。
- `agent.spawn` 的 `e.resume` 代表續跑，避免重複計數。續跑時修改 model 不會生效，fork 會沿用父層模型。不要在每次 `agent.spawn` 中無條件再啟動代理。
- `await $.session.send({ to: { agentId }, text })` 或 `to: { sessionId }`。`isDelivered` 只保證已排入佇列或收件匣。檢查失敗原因，訊息接收用 `session.receive`，不要把傳送者名稱當作身分驗證。
- 若工作需週期執行，在 `session.start` 建立 `$.clock.every`，用執行中旗標避免重疊，並在 `finally` 清除旗標。重載會停掉舊計時器。`$.prompt.submit` 可能等到工作階段閒置，避免在阻塞當前 turn 的 hook 中等待它。每輪自動提交前設定停止條件，避免無限消耗模型費用。

## 6. 設定與狀態管理

| 需求 | 儲存位置 | 生命周期與限制 |
| --- | --- | --- |
| 臨時計數、目前頁籤 | 模組變數 | 重載即重設。改值後呼叫 `$.ui.invalidate('ui.render')` |
| 重載後保留的 UI 狀態 | `$.state` | 讀取的畫面會自動訂閱。預設在 `/clear`、`/resume`、`/branch` 或工作階段結束後重設 |
| 同機跨工作階段偏好 | `$.store` | 以 plugin 區隔的 JSON，總計 4 MiB。受清理週期、VM 生命週期影響，需有預設值 |
| 由使用者配置 | `plugin.json` 的 `userConfig` | `register(on, options)` 取得含預設值的設定。敏感值不要進 log、store、prompt 或版本庫 |

**使用者設定**。將以下物件的欄位合併到 manifest。入口匯入 `import type { On, PluginOptions } from 'claude-code'`，改成 `register(on: On, options: PluginOptions)`，用 `options.showBand !== false` 決定是否畫出資訊列。

```json
{
  "userConfig": {
    "showBand": {
      "type": "boolean",
      "title": "顯示統計",
      "description": "在輸入框上方顯示 Read 統計",
      "default": true
    }
  }
}
```

**反應式狀態**。若新增「隱藏統計」偏好，於 manifest 加入 `"types": "./types/index.d.ts"`，並建立自己維護的 `read-meter/types/index.d.ts`。它與 CLI 產生的 `.claude-plugin/types/` 分開。

```ts
declare module 'claude-code' {
  interface PluginState {
    'read-meter': { hidden: boolean }
  }
}
```

入口頂層加入 `import { atom, read, update } from 'claude-code'` 與 `const hidden = atom({ plugin: 'read-meter', key: 'hidden' }, false)`。在 `ui.render` 內用 `if (await read($, hidden)) return next(e)`。由另一個指令或按鈕呼叫 `await update($, hidden, v => !v)`。狀態名稱要是常值，禁止在 render 本體寫入。

**跨工作階段並行更新**。單純 `get` 再 `set` 可能丟失他人的更新。以下是可放在入口頂層的 helper，衝突時重讀重算，最多嘗試三次。呼叫端應處理 `false` 與例外。

```ts
import type { EngineInterface } from 'claude-code'

async function incrementSaved($: EngineInterface) {
  for (let attempt = 0; attempt < 3; attempt++) {
    const r = await $.store.get('total', { isVersioned: true })
    const n = typeof r.value === 'number' ? r.value : 0
    const write = await $.store.set('total', n + 1, { ifVersion: r.version })
    if (write.isSet) return true
  }
  return false
}
```

## 7. 自動化測試與驗收

測試檔命名為 `*.test.ts` 或 `*.test.tsx`。以下可單獨存成 `read-meter/tests/basic.test.ts`。已下載 [完整五項測試](./read-meter/tests/read-meter.test.ts) 時，無須另存。

```ts
import { expect, test } from 'claude-code/testing'

test('拒絕一次 Read，查詢應只增加 denied', async ($, on) => {
  on('tool.call', () => ({ deny: 'fixture' }))
  const r = await $.tool.call({ tool: 'Read', file_path: '/work/example.txt' })
  expect(r.deny).toBe('fixture')
  const answer = await $.command.run({
    command: 'read-meter', args: '', origin: { kind: 'composer' },
    presentation: { isFullscreen: false, columns: 80 }
  })
  expect(answer.text).toBe('Read  ok=0  error=0  denied=1')
})
```

### 測試替身怎麼寫

測試中的 `$` 是引擎模擬器，從外面觸發事件。Mod 中的 `$` 則是 handler 主動呼叫的 API。每個測試會重新載入模組，**不自動觸發 `session.start`**。所有 stub 必須在第一次使用測試的 `$` 之前註冊。

| 想驗證的路徑 | 替身或操作 |
| --- | --- |
| 啟動時註冊指令 | stub `command.register` 和 `session.start` 後呼叫 `$.session.start(...)`，另外斷言收到的名稱，避免 hook 被略過仍誤判成功 |
| 引擎事件 | `on('tool.call', () => ({ result: 'fixture' }))`。依事件回傳，拒絕測 `{ deny: 'blocked' }`，錯誤測 `{ isError: true, result: 'failed' }` |
| API 操作 | `on('fs.read', () => ({ value: 'sample' }))`。`OpEventOf` 內的操作依 `OpValueOf` 包成 `{ value }`，或用 `{ deny: '原因' }` 模擬 API 被拒絕 |
| 時間與儲存 | 從 `claude-code/testing` 匯入 `mock`，使用 `mock.clock(on)`、`mock.store(on, { total: 7 })`、`mock.env(on, { CI: 'true' })` |
| 介面 | `$.ui.mount` 指定 plugin、surface、component 和 props，面板另給 requestId。`await ui.press({ key: 'reset-read' })` 後用 `ui.find` 斷言，最後 `await ui.unmount()` |
| 串流 | `turn.step` 替身用 `async function*`。逐次呼叫 `stream.next()` 直到 `done`，分別驗證 chunk 及最後的 `value` |

官方教學有些 stub 使用簡化資料。此快照的 `OpValueOf['command.register']` 需要 `{ command: string }`，完整測試採 `{ value: { command: e.name } }`。測試的 `command.run` 按 `CommandRunInput` 補齊 `origin` 和 `presentation`。遇到不同版本，先比對本機型別，再修改 fixture。

### 建議驗收流程

在本指南所在目錄執行。`plugin validate` 讀設定與靜態呼叫，`plugin test` 用 CLI 內建套件跑測試，不需要模型、登入或外網。`tsc` 是額外的型別檢查，需要先互動載入取得型別、tsconfig 及本機 TypeScript 5.4 以上。

```bash
claude --version
claude plugin validate ./read-meter
claude plugin test ./read-meter
claude --plugin-dir ./read-meter
# 結束互動工作階段後
tsc --noEmit -p ./read-meter
claude -p "/read-meter" --plugin-dir ./read-meter
claude -p "/read-meter bad" --plugin-dir ./read-meter
```

- [ ] `validate` 列出 `session.start`、`tool.call{tool=Read}`、`command.run{command=read-meter}`、`ui.render{component=AbovePrompt}`。確認 `calls` 含 `$.command.register`、`$.ui.invalidate`，並核對任何非預期的檔案、程序、環境與網路存取。
- [ ] 完整套件預期五項通過。啟動有註冊，Read 僅轉交一次，其他工具與指令照常，錯誤參數保留狀態，窄螢幕不覆蓋原畫面。
- [ ] 互動測試確認資訊列有更新，`/read-meter reset` 立即歸零。修改顯示字串後檢查重載，還原修改再測。測試套件只驗證元件樹，實際排版仍需終端機確認。
- [ ] 新程序 `-p "/read-meter"` 預期文字含 `Read  ok=0  error=0  denied=0`。最後一條故意傳錯參數，應顯示用法並回傳 2。Bash 用 `echo $?`，PowerShell 用 `$LASTEXITCODE`，緊接該命令讀取。
- [ ] 自訂 guard 額外測拒絕、例外、逾時、使用者取消與無人回覆。確認拒絕前下游呼叫數為零。外部整合測非零 exit code、網路失敗、無效 JSON 與結構不符。

## 8. 除錯、限制與發布

```bash
claude --debug-file ./mod-debug.log --plugin-dir ./read-meter
```

在另一個終端機以 `grep -E 'read-meter|hook skipped|refused' ./mod-debug.log` 或 PowerShell 的 `Select-String -Path ./mod-debug.log -Pattern 'read-meter|hook skipped|refused'` 搜尋。只記錄事件名稱、耗時與錯誤分類，避免提交 log、憑證或工作階段內容。

| 症狀 | 優先檢查 |
| --- | --- |
| `validate` 成功，卻沒有 hooks | `--plugin-dir` 是否指向含 manifest 的根目錄，`hooks/hooks.json` 位置、`modules` 路徑、事件拼字與靜態分析。通過 validate 不保證所有事件都存在 |
| `/plugin` 找不到 Mod | CLI 版本、工作區信任、`--bare`、`--safe-mode`、`disableAllHooks`、`allowManagedModsOnly`、組織策略。勿自行放寬安全設定 |
| 想確認環境是否允許 Mods | 在沒有 Mod 的空目錄執行 `claude plugin test`。`no hooks module to load` 表示未找到模組，`hooks modules are turned off` 表示受到限制。此探測無法排除所有受管政策 |
| `hook skipped` 或 `no implementation for` | 核對回傳形狀、逾時、缺少的 stub，以及 `next` 是否已完成。查看測試錯誤中的 `the engine reported` |
| 指令不見或回覆空白 | 排除內建名稱衝突、`session.start` 中途失敗、matcher 含斜線，確認 `command.run` 有直接回答 |
| 面板沒畫出來 | 檢查 surface、`isPlaced`、`requestId`、UI key、可用欄寬及 `invalidate`。`-p` 和 Agent SDK 無繪圖介面 |
| 改完沒生效 | 確認正在開發 `--plugin-dir` 指向的原始碼，查看重載錯誤。先用新 session 排除舊模組，別直接改已安裝的快取副本 |

**執行預算**。2.1.339 起一般 hook 自身執行上限 40 秒，`.catch` 為 15 秒。更早版本分別為 10 秒與 1 秒。一般計時排除 `next` 與多數 API 等待，但包含 `$.clock.sleep`。`prompt.edit` 僅 50 ms，`ui.key` 每次按鍵的所有處理合計 50 ms。`process.run` 預設 30 秒，stdout 與 stderr 各 4 MiB，需檢查截斷旗標。`http.fetch` 上限 30 秒，回覆可能在 4 MiB 截斷或直接拒絕。更多限制見官方 reference。

**權限與發布**。Mod 透過 API 可使用執行者的檔案、程序與網路權限。只載入可信程式，審查輸入、路徑、目的主機及命令參數。禁止將不可信字串拼進 shell。多人共用前檢查 `validate` 列出的能力、測試與版本差異。由 Claude 在互動工作階段建立的暫存 Mod 常在 `~/.claude/dev-mods/<session-id>/`，要保留就複製到受版本控制的位置。

若要在內網發佈，另建 `team-market/`，把完整 plugin 放到 `team-market/plugins/read-meter/`，在 `team-market/.claude-plugin/marketplace.json` 建立以下索引。只分發原始碼、必要資源與自有型別，排除本機產生的型別與 log。

```json
{
  "name": "team-market",
  "owner": { "name": "Engineering" },
  "plugins": [
    { "name": "read-meter", "source": "./plugins/read-meter" }
  ]
}
```

```bash
claude plugin validate ./team-market/plugins/read-meter
claude plugin validate ./team-market
claude plugin marketplace add ./team-market
claude plugin install read-meter@team-market
claude plugin list
```

從新 session 確認 `/plugin` 與 `/read-meter`。正式更新時調整 manifest 版本，保留上一版供回退。單次試跑只需 `--plugin-dir`，不必建立 marketplace。

## 9. 可直接交給 AI 的任務模板

```text
依這份指南建立 Claude Code CLI Mod。
需求：<觸發條件、預期行為、明確排除項目>
使用環境：<CLI 版本、作業系統、互動或 -p、是否限制外網>
允許的副作用：<檔案、程序、服務、模型與持久化範圍>
驗收：<正向、未命中、拒絕、錯誤與取消各自的預期結果>

先檢查現有專案和目標 CLI 型別，列出事件、matcher、API、結果型別。
直接建立完整 plugin、測試與操作說明。沿用既有設定，未命中時保留原行為。
執行 validate、plugin test、可用的型別檢查和適用的互動或 -p 測試。
列出變更檔案、執行方式、實際結果、尚未測試的項目及限制。
```

## 官方查核來源

- [Mods 概覽與支援環境](https://code.claude.com/docs/en/plugins/mods/overview) · [建立與重載](https://code.claude.com/docs/en/plugins/mods/create) · [事件與錯誤處理](https://code.claude.com/docs/en/plugins/mods/events)
- [Mods API](https://code.claude.com/docs/en/plugins/mods/api) · [介面與狀態](https://code.claude.com/docs/en/plugins/mods/interface) · [型別與限制](https://code.claude.com/docs/en/plugins/mods/reference)
- [測試套件](https://code.claude.com/docs/en/plugins/mods/test) · [除錯](https://code.claude.com/docs/en/plugins/mods/troubleshoot) · [組織管理](https://code.claude.com/docs/en/plugins/mods/admin)
- [Manifest](https://code.claude.com/docs/en/plugins/manifest-reference) · [建立 marketplace](https://code.claude.com/docs/en/plugins/create-marketplace) · [官方內建 Mod 原始碼與測試](https://github.com/anthropics/claude-code/tree/main/mods)
