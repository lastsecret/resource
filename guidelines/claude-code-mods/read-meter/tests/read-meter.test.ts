import { expect, test } from 'claude-code/testing'

const emptyLine = 'Read  ok=0  error=0  denied=0'
const query = {
  command: 'read-meter', args: '',
  origin: { kind: 'composer' },
  presentation: { isFullscreen: false, columns: 80 }
} as const

test('啟動時註冊指令，保留工作目錄', async ($, on) => {
  const names: string[] = []
  on('command.register', ($, e) => {
    names.push(e.name)
    return { value: { command: e.name } }
  })
  on('session.start', ($, e) => ({ cwd: e.cwd }))
  const started = await $.session.start({ cwd: '/work', surface: 'terminal', isInteractive: true })
  expect(started.cwd).toBe('/work')
  expect(names).toEqual(['read-meter'])
  expect((await $.command.run(query)).text).toBe(emptyLine)
})

test('每個 Read 只下傳一次，三種結果分開計數並原樣回傳', async ($, on) => {
  let calls = 0
  on('tool.call', () => {
    calls += 1
    if (calls === 1) return { result: 'fixture' }
    if (calls === 2) return { isError: true, result: 'missing' }
    return { deny: 'blocked' }
  })
  const read = { tool: 'Read', file_path: '/work/example.txt' } as const
  expect((await $.tool.call(read)).result).toBe('fixture')
  expect((await $.tool.call(read)).isError).toBe(true)
  expect((await $.tool.call(read)).deny).toBe('blocked')
  expect(calls).toBe(3)
  expect((await $.command.run(query)).text).toBe('Read  ok=1  error=1  denied=1')
})

test('其他工具與其他指令都交給下一層', async ($, on) => {
  on('tool.call', () => ({ result: 'other' }))
  on('command.run', () => ({ text: 'downstream' }))
  const r = await $.tool.call({ tool: 'Bash', command: 'pwd' })
  expect(r.result).toBe('other')
  expect((await $.command.run({ ...query, command: 'other' })).text).toBe('downstream')
  expect((await $.command.run(query)).text).toBe(emptyLine)
})

test('錯誤參數保留計數，reset 清除計數', async ($, on) => {
  on('tool.call', () => ({ deny: 'blocked' }))
  await $.tool.call({ tool: 'Read', file_path: '/work/a.txt' })
  const bad = await $.command.run({ ...query, args: 'clear' })
  expect(bad.exitCode).toBe(2)
  expect((await $.command.run(query)).text).toBe('Read  ok=0  error=0  denied=1')
  expect((await $.command.run({ ...query, args: ' reset ' })).text).toBe(emptyLine)
  expect((await $.command.run(query)).text).toBe(emptyLine)
})

test('終端機顯示統計，寬度不夠就交還原畫面', async ($) => {
  for (const bodyColumns of [80, 10]) {
    const ui = await $.ui.mount({
      plugin: 'read-meter', surface: 'terminal', component: 'AbovePrompt',
      props: {
        hasSurvey: false, isCollapsed: false, isWorking: false,
        bodyColumns, maxRows: 3, scroll: { offset: 0, bodyRows: 3 }, view: {}
      }
    })
    if (bodyColumns === 80) {
      expect(await ui.find({ type: 'Text', text: emptyLine })).toBeDefined()
    } else {
      expect(await ui.keepsBeneath()).toBe(true)
    }
    await ui.unmount()
  }
})
