import { useEffect, useRef, useState } from 'react'
import { FileUp, Layers3 } from 'lucide-react'
import { api, base } from '../store/api'
import type { DocumentRecord, IndexRecord, Job } from '../store/types'
import { consumeEvents } from '../store/sse'
import { ErrorNotice, Loading } from './ui'

function existingResource(error: unknown, key: 'document_id' | 'index_id') {
  if (!error || typeof error !== 'object' || !('status' in error) || error.status !== 409 ||
      !('data' in error) || !error.data || typeof error.data !== 'object' || !('detail' in error.data)) return
  const {detail} = error.data
  if (detail && typeof detail === 'object' && key in detail) {
    const value = (detail as Record<string, unknown>)[key]
    if (typeof value === 'string') return value
  }
}

async function readResource<T>(path: string, signal: AbortSignal): Promise<T> {
  const response = await fetch(base + path, {signal})
  if (!response.ok) throw new Error('This PDF or index is unavailable. Refresh the workspace and try again.')
  return response.json()
}

async function waitForResource<T extends {status: string}>(path: string, active: string[], signal: AbortSignal) {
  const deadline = Date.now() + 120000
  do {
    const item = await readResource<T>(path, signal)
    if (!active.includes(item.status)) return item
    await new Promise((resolve) => setTimeout(resolve, 900))
  } while (Date.now() < deadline && !signal.aborted)
  signal.throwIfAborted()
  throw new Error('Processing is still in progress. Try again shortly or check the Knowledge Base.')
}

async function watchJob(id: string, signal: AbortSignal, onProgress: (message: string) => void) {
  let final: Job | undefined
  const response = await fetch(base + '/jobs/' + id + '/events', {signal})
  await consumeEvents<Job>(response, (job) => {
    final = job
    if (job.progress?.message) onProgress(job.progress.message)
  })
  if (!final || final.status !== 'completed') throw new Error(final?.error_message || 'Processing did not finish. Try again.')
}

export function PdfChatSetup({activeIndex, disabled, maxUpload, setPreparing, activate}: {
  activeIndex?: IndexRecord
  disabled: boolean
  maxUpload?: number
  setPreparing: (value: boolean) => void
  activate: (index: IndexRecord) => Promise<void>
}) {
  const {data: documents, refetch: refetchDocuments} = api.useDocsQuery()
  const {data: strategies, error: strategyError} = api.useStrategiesQuery()
  const [upload] = api.useUploadMutation()
  const [build] = api.useCreateIndexMutation()
  const [retryExtraction] = api.useProcessMutation()
  const [selected, setSelected] = useState('')
  const [strategy, setStrategy] = useState('')
  const [progress, setProgress] = useState('')
  const [error, setError] = useState<unknown>()
  const input = useRef<HTMLInputElement>(null)
  const operation = useRef<AbortController | null>(null)
  const pdfs = documents?.filter((d) => d.mime_type === 'application/pdf' && d.status !== 'deleting') ?? []
  const documentId = selected || activeIndex?.document_id || ''
  const method = strategy || (activeIndex?.document_id === documentId ? activeIndex?.strategy_id : undefined) || 'section_aware'
  const blocked = disabled || !!progress

  useEffect(() => () => operation.current?.abort(), [])

  async function prepare(file?: File) {
    if (blocked || operation.current || !strategies?.length || (!file && !documentId)) return
    setError(undefined)
    if (file && (!/\.pdf$/i.test(file.name) || (maxUpload !== undefined && file.size > maxUpload * 1024 ** 2))) {
      setError(new Error('Choose a PDF within the workspace upload limit.'))
      return
    }
    const controller = new AbortController()
    const {signal} = controller
    operation.current = controller
    setPreparing(true)
    setProgress(file ? 'Uploading PDF' : 'Preparing PDF')
    try {
      let id = documentId
      if (file) {
        const form = new FormData()
        form.set('file', file)
        let jobId: string | undefined
        try {
          const uploaded = await upload(form).unwrap()
          id = uploaded.document.id
          jobId = uploaded.job_id
        } catch (e) {
          const duplicate = existingResource(e, 'document_id')
          if (!duplicate) throw e
          id = duplicate
        }
        signal.throwIfAborted()
        setSelected(id)
        if (jobId) await watchJob(jobId, signal, setProgress)
        void refetchDocuments()
      }
      const document = await waitForResource<DocumentRecord>('/documents/' + id, ['pending', 'processing'], signal)
      if (!file && document.status === 'failed') {
        const retried = await retryExtraction(id).unwrap()
        await watchJob(retried.job_id, signal, setProgress)
      } else if (document.status !== 'completed') {
        throw new Error(document.error_message || 'This PDF could not be prepared. Choose it from the list to retry.')
      }

      setProgress('Building the selected index')
      let indexId: string
      let indexJob: string | undefined
      try {
        const result = await build({document_id: id, strategy_id: method, params: {}}).unwrap()
        indexId = result.index.id
        indexJob = result.job_id
      } catch (e) {
        const existing = existingResource(e, 'index_id')
        if (!existing) throw e
        indexId = existing
      }
      signal.throwIfAborted()
      if (indexJob) await watchJob(indexJob, signal, setProgress)
      const index = await waitForResource<IndexRecord>('/indexes/' + indexId, ['pending', 'running'], signal)
      if (index.status !== 'ready') throw new Error(index.error_message || 'The selected index is unavailable. Try preparing it again.')
      await activate(index)
    } catch (e) {
      if (!signal.aborted) setError(e)
    } finally {
      operation.current = null
      if (!signal.aborted) {
        setProgress('')
        setPreparing(false)
      }
    }
  }

  return <section className="panel" aria-label="PDF chat setup">
    <div className="panel-head"><h2><FileUp size={18} /> Chat with a PDF</h2></div>
    <div className="panel-padding stack">
      <div className="pdf-chat-controls">
        <label className="field">PDF document<select value={pdfs.some((d) => d.id === documentId) ? documentId : ''} disabled={blocked}
          onChange={(e) => setSelected(e.target.value)}>
          <option value="">Choose an uploaded PDF</option>
          {pdfs.map((d) => <option key={d.id} value={d.id}>{d.filename}</option>)}
        </select></label>
        <label className="field">Chunking method<select value={method} disabled={blocked || !strategies?.length} onChange={(e) => setStrategy(e.target.value)}>
          {strategies?.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
        </select></label>
        <div className="actions start">
          <input ref={input} type="file" accept=".pdf,application/pdf" hidden aria-label="Choose PDF to upload" disabled={blocked}
            onChange={(e) => {const file = e.target.files?.[0]; if (file) void prepare(file); e.target.value = ''}} />
          <button className="button primary" disabled={blocked || !strategies?.length} onClick={() => input.current?.click()}><FileUp size={16} />Upload PDF</button>
          <button className="button secondary" disabled={blocked || !pdfs.some((d) => d.id === documentId) || !strategies?.length}
            onClick={() => void prepare()}><Layers3 size={16} />Use this method</button>
        </div>
      </div>
      {progress ? <Loading label={progress} /> : activeIndex && <p className="muted">Active chat source <strong>{activeIndex.name}</strong></p>}
      <ErrorNotice error={error ?? strategyError} />
    </div>
  </section>
}
