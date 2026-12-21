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
