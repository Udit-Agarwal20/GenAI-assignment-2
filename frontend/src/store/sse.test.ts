import { describe, expect, it } from 'vitest'
import { consumeEvents } from './sse'

describe('streaming protocol', () => {
  it('reassembles split event frames and preserves Unicode', async () => {
    const encoder = new TextEncoder()
    const payload = encoder.encode('data: {"answer":"é 🧪"}\n\ndata: {"done":true}\n\n')
    const body = new ReadableStream<Uint8Array>({
      start(controller) {
        for (let i = 0; i < payload.length; i += 3) controller.enqueue(payload.slice(i, i + 3))
        controller.close()
      },
    })
    const events: unknown[] = []
    await consumeEvents(new Response(body), (event) => events.push(event))
    expect(events).toEqual([{answer:'é 🧪'}, {done:true}])
  })
  it('surfaces JSON API errors', async () => {
    await expect(consumeEvents(new Response(JSON.stringify({detail:'Index required'}), {status:409}), () => {}))
      .rejects.toThrow('Index required')
  })
})
