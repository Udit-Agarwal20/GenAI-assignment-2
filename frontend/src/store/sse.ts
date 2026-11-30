export async function consumeEvents<T>(response: Response, onEvent: (event: T) => void) {
  if (!response.ok) {
    const data = await response.json().catch(() => undefined) as {detail?: string} | undefined
    throw new Error(typeof data?.detail === 'string' ? data.detail : 'Request failed (' + response.status + ').')
  }
  if (!response.body) throw new Error('Streaming is unavailable in this browser.')
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader()
  let pending = ''
  try {
    for (;;) {
      const {value, done} = await reader.read()
      if (done) break
      pending += value
      const frames = pending.split(/\r?\n\r?\n/)
      pending = frames.pop() ?? ''
      for (const frame of frames) {
        const payload = frame.split(/\r?\n/).filter((line) => line.startsWith('data:')).map((line) => line.slice(5).trimStart()).join('\n')
        if (payload) onEvent(JSON.parse(payload) as T)
      }
    }
  } finally {reader.releaseLock()}
}
