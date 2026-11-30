import { useEffect, useRef, useState, type FormEvent } from 'react'
import { ArrowDown, ArrowRight, ArrowUp, ArrowUpRight, AudioLines, BookOpen, Copy, History, Plus, RotateCw, Square } from 'lucide-react'
import { Link, useSearchParams } from 'react-router-dom'
import ReactMarkdown from 'react-markdown'
import { toast } from 'sonner'
import { api, base } from '../store/api'
import { setStage, setTrace, useAppDispatch } from '../store/store'
import { PdfChatSetup } from '../components/PdfChatSetup'
import { CodeBlock } from '../components/CodeBlock'
import { consumeEvents } from '../store/sse'
import type { Chunk, Citation, IndexRecord, Message, Trace } from '../store/types'
import { Empty, ErrorNotice, Heading, Loading } from '../components/ui'
import { SourceViewer, type SourceLocation } from '../components/SourceViewer'

type ChatEvent = {type: 'start'; conversation_id: string} | {type:'stage'; stage:string} |
  {type:'evidence'; chunks:Chunk[]} | {type:'chunk'|'error'; content:string} |
  {type:'done'; citations:Citation[]; trace:Trace}
const suggested = ['Summarize the main policy requirements.', 'Which exceptions are documented?', 'Who approves changes to this process?']

function Answer({message, open}: {message: Message; open: (source: SourceLocation) => void}) {
  const content = message.content.replace(/\[(E\d+)\]/g, (match, id: string) =>
    message.citations.some((c) => c.id === id) ? '[' + id + '](#citation-' + id + ')' : match)
  return <div className={'message ' + message.role}>
    {message.role === 'assistant' && <span className="message-avatar"><AudioLines size={18} /></span>}
    <div className="message-body">
    {message.role === 'user' ? <p>{message.content}</p> :
      <><ReactMarkdown skipHtml components={{
        code: ({className, children}) => className ? <CodeBlock className={className}>{children}</CodeBlock> : <code>{children}</code>,
        img: ({alt}) => <span>{alt}</span>,
        a: ({href, children}) => {
          const citation = message.citations.find((c) => href === '#citation-' + c.id)
          return citation ? <button className="cite" title={citation.filename || 'Open source'} onClick={() =>
            open({id:citation.document_id,page:citation.page || 1,label:citation.filename})}>{children}</button> : <span>{children}</span>
        },
      }}>{content}</ReactMarkdown>
      {!!message.citations.length && <div className="message-citations">{message.citations.map((c) =>
        <button className="button secondary compact" key={c.id} onClick={() => open({id:c.document_id,page:c.page || 1,label:c.filename})}>
          {c.id} · {c.filename || 'Source'}{c.page ? ' · p. ' + c.page : ''}</button>)}</div>}
      {message.content && <button className="icon-button" aria-label="Copy response" title="Copy response" onClick={() =>
        navigator.clipboard.writeText(message.content).then(() => toast.success('Response copied')).catch(() => toast.error('Clipboard unavailable'))}><Copy size={15} /></button>}</>}
    </div>
  </div>
}

export default function Assistant() {
  const [url, setUrl] = useSearchParams()
  const conversationId = url.get('conversation') || ''
  const [indexIds, setIndexIds] = useState<string[]>([])
  const [question, setQuestion] = useState('')
  const [mode, setMode] = useState('hybrid')
  const [rerank, setRerank] = useState(false)
  const [multi, setMulti] = useState(false)
  const [adjacent, setAdjacent] = useState(false)
  const [mmr, setMmr] = useState(false)
  const [pending, setPending] = useState<{question: string; answer: string; id?: string; chunks?: Chunk[]; citations?: Citation[]; regenerate?: boolean}>()
  const [source, setSource] = useState<SourceLocation>()
  const [error, setError] = useState<unknown>()
  const [busy, setBusy] = useState(false)
  const [preparing, setPreparing] = useState(false)
  const [status, setStatus] = useState('')
  const controller = useRef<AbortController>(null)
  const mounted = useRef(false)
  const last = useRef<HTMLDivElement>(null)
  const dispatch = useAppDispatch()
  const indexes = api.useIndexesQuery(undefined, {pollingInterval: 2000})
  const settings = api.useSettingsQuery()
  const conversation = api.useConversationQuery(conversationId, {skip: !conversationId})
  const ready = indexes.data?.filter((i) => i.status === 'ready') ?? []
  const selectedIds = indexIds.filter((id) => ready.some((i) => i.id === id))
  const idx = ready.find((i) => i.id === selectedIds[0])
  const messages = conversation.currentData?.messages ?? []
  const lastQuestion = [...messages].reverse().find((m) => m.role === 'user')?.content
  const evidence = pending?.chunks ?? [...messages].reverse().find((m) => m.role === 'assistant')?.retrieval_data?.chunks ?? []

  useEffect(() => {
    mounted.current = true
    return () => {mounted.current = false; controller.current?.abort(); dispatch(setStage(null))}
  }, [dispatch])
  useEffect(() => {
    if (selectedIds.length || !ready.length || (conversationId && conversation.isFetching && !conversation.currentData)) return
    const preferred = url.get('index') || conversation.currentData?.index_id
    const next = preferred ? ready.find((i) => i.id === preferred) : ready[0]
    if (next) setIndexIds([next.id])
  }, [ready, conversation.currentData, conversation.isFetching, conversationId, selectedIds.length, url])
  useEffect(() => {if (pending) last.current?.scrollIntoView({block:'nearest'})}, [pending])

  async function activatePdf(index: IndexRecord) {
    await indexes.refetch().unwrap()
    if (!mounted.current) return
    if (selectedIds.length !== 1 || selectedIds[0] !== index.id) {
      setError(undefined)
      setSource(undefined)
      setIndexIds([index.id])
      setUrl({index:index.id})
    }
    toast.success('PDF ready for questions')
  }

  async function ask(text: string, regenerate = false) {
    if (!text.trim() || busy || preparing || !selectedIds.length) return
    const signal = new AbortController()
    controller.current = signal
    let created = conversationId
    let completed = false
    setError(undefined)
    setBusy(true)
    setStatus('Preparing query')
    setPending({question:text,answer:'',regenerate})
    setQuestion('')
    dispatch(setTrace(null))
    dispatch(setStage('query processing'))
    try {
      const response = await fetch(base + '/chat/stream', {method:'POST',headers:{'Content-Type':'application/json'},signal:signal.signal,
        body:JSON.stringify({message:text,conversation_id:conversationId || null,index_ids:selectedIds,retrieval_mode:mode,rerank,multi_query:multi,mmr,regenerate,adjacent_context:adjacent})})
      await consumeEvents<ChatEvent>(response, (event) => {
        if (event.type === 'start') {created = event.conversation_id; return}
        if (event.type === 'stage') {setStatus(event.stage); dispatch(setStage(event.stage)); return}
        if (event.type === 'error') throw new Error(event.content)
        if (event.type === 'done') {
          completed = true
          dispatch(setTrace(event.trace))
          setPending((p) => p && {...p,citations:event.citations})
        } else if (event.type === 'evidence') setPending((p) => p && {...p,chunks:event.chunks})
        else if (event.type === 'chunk') setPending((p) => p && {...p,answer:p.answer + event.content})
      })
      if (!completed) throw new Error('Answer stream ended before completion.')
    } catch (e) {
      if (mounted.current && signal.signal.aborted) toast.info('Generation stopped')
      else if (mounted.current) setError(e)
    } finally {
      dispatch(setStage(null))
      if (created) {
        dispatch(api.util.invalidateTags(['Conversations','Analytics']))
        try {await dispatch(api.endpoints.conversation.initiate(created, {subscribe:false,forceRefetch:true})).unwrap()} catch { /* API error is surfaced by the conversation view */ }
        if (mounted.current) setUrl({conversation:created}, {replace:true})
      }
      if (mounted.current) {setPending(undefined); setBusy(false); setStatus('')}
    }
  }

  return <div className="page assistant-page">
    <Heading kicker="DOCUMENT ASSISTANT" title="AI Assistant" action={<div className="actions">
      <Link className="button secondary" to="/workspace/history"><History size={17} />History</Link>
      <button className="button primary" onClick={() => {setUrl({}); setQuestion(''); setError(undefined)}} disabled={busy || preparing}><Plus size={17} />New chat</button>
    </div>}>Upload a PDF, choose how to split it, and ask questions with page citations.</Heading>
    <PdfChatSetup activeIndex={idx} disabled={busy} maxUpload={settings.data?.max_upload_size_mb} setPreparing={setPreparing} activate={activatePdf} />
    <div className="split-grid inspector-layout">
      <section className="panel chat-panel">
        <div className="panel-head"><h2><BookOpen size={17} /> {conversation.currentData?.title || 'New conversation'}</h2></div>
        <div className="chat-config"><label className="field">Primary index<select value={selectedIds[0] || ''} disabled={busy || preparing}
          onChange={(e) => setIndexIds(e.target.value ? [e.target.value] : [])}><option value="">Select a ready index</option>
          {ready.map((i) => <option key={i.id} value={i.id}>{i.name}</option>)}</select></label>
          <label className="field">Retrieval<select value={mode} onChange={(e) => {setMode(e.target.value); if (e.target.value === 'lexical') setMmr(false)}} disabled={busy || preparing}>
            <option value="hybrid">Hybrid</option><option value="dense">Dense</option><option value="lexical">Lexical</option></select></label></div>
        <details className="inline-details chat-options"><summary>Scope and retrieval options</summary>
          <div className="actions start"><label className="check-field"><input type="checkbox" checked={rerank} disabled={busy || !settings.data?.reranker_model} onChange={(e) => {setRerank(e.target.checked); if (e.target.checked) setMmr(false)}} />Rerank</label>
            <label className="check-field"><input type="checkbox" checked={mmr} disabled={busy || mode === 'lexical' || rerank} onChange={(e) => setMmr(e.target.checked)} />MMR diversity</label>
            <label className="check-field"><input type="checkbox" checked={multi} disabled={busy || preparing} onChange={(e) => setMulti(e.target.checked)} />Multi-query</label>
            <label className="check-field"><input type="checkbox" checked={adjacent} disabled={busy || preparing} onChange={(e) => setAdjacent(e.target.checked)} />Neighboring context</label></div>
          {idx && ready.filter((i) => i.id !== idx.id && i.embedding_model === idx.embedding_model).map((i) => <label className="check-field" key={i.id}>
            <input type="checkbox" checked={selectedIds.includes(i.id)} disabled={busy || (!selectedIds.includes(i.id) && selectedIds.length >= 8)} onChange={(e) =>
              setIndexIds(e.target.checked ? [...selectedIds,i.id] : selectedIds.filter((id) => id !== i.id))} />{i.name}</label>)}</details>
        {ready.length > 0 && !selectedIds.length && (url.has('index') || conversation.currentData?.index_id) &&
          <p className="notice chat-notice">The previous index is unavailable. Select a ready index to continue.</p>}
        {settings.data && !settings.data.generation_enabled && <p className="notice chat-notice">Generation is disabled. You can still retrieve and inspect source passages.</p>}
        {settings.data?.external_document_processing && <p className="notice chat-notice">Configured remote providers may receive query or source data.</p>}
        <ErrorNotice error={error ?? conversation.error ?? indexes.error} />
        {!ready.length ? <Empty title="Add a PDF to start chatting">Choose a chunking method and upload a PDF above.</Empty> :
          !messages.length && !pending ? <div className="chat-intro"><span className="empty-icon"><AudioLines size={27} /></span><h2>What would you like to find?</h2>
            <p>Choose an index, then ask about the documents it contains.</p><div className="prompt-list">{suggested.map((q) => <button key={q} onClick={() => setQuestion(q)}>{q}<ArrowRight size={15} /></button>)}</div></div> :
          <div className="messages" aria-live="polite">
            {messages.filter((m, i) => !(pending?.regenerate && i === messages.length - 1 && m.role === 'assistant')).map((m) => <Answer key={m.id} message={m} open={setSource} />)}
            {pending && !pending.regenerate && <Answer message={{id:'pending-user',role:'user',content:pending.question,citations:[]}} open={setSource} />}
            {pending?.answer ? <Answer message={{id:'pending-assistant',role:'assistant',content:pending.answer,citations:pending.citations ?? []}} open={setSource} /> : busy && <Loading label={status} />}
            <div ref={last} />
          </div>}
        <form className="composer" onSubmit={(e: FormEvent) => {e.preventDefault(); void ask(question)}}>
          <label className="sr-only" htmlFor="question">Question</label><textarea id="question" rows={2} maxLength={4000} value={question} onChange={(e) => setQuestion(e.target.value)}
            placeholder="Ask about your documents…" onKeyDown={(e) => {if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {e.preventDefault(); void ask(question)}}} />
          <div className="composer-actions">{lastQuestion && !busy && <button type="button" className="icon-button" aria-label="Regenerate answer" title="Regenerate answer" disabled={!selectedIds.length} onClick={() => void ask(lastQuestion,true)}><RotateCw size={17} /></button>}
          {busy ? <button type="button" className="button secondary compact" onClick={() => controller.current?.abort()}><Square size={14} />Stop</button> :
            <button className="button primary send" aria-label="Send question" disabled={preparing || !question.trim() || !selectedIds.length}><ArrowUp size={19} /></button>}</div>
        </form>
      </section>
      <aside className="panel inspector">
        <div className="panel-head"><h2><BookOpen size={17} /> Evidence</h2><span className="mono muted">{evidence.length} passages</span></div>
        {evidence.length ? evidence.map((c, i) => <details className="evidence-card" key={c.chunk_id}>
          <summary><span className="cite">E{i+1}</span><span><strong>{c.filename || 'Source'}</strong><small>{c.page_start ? 'Page ' + c.page_start : 'Extracted text'}{c.section_title ? ' · ' + c.section_title : ''}</small></span><ArrowDown size={15} /></summary>
          <div className="chunk-body"><pre>{c.original_text}</pre><button className="button secondary compact" onClick={() =>
            setSource({id:c.document_id,page:c.page_start || 1,label:c.filename})}>Open source <ArrowUpRight size={15} /></button></div>
        </details>) : <Empty title="No evidence yet">Retrieved passages appear here when you ask a question.</Empty>}
        <div className="panel-padding border-top"><Link className="button secondary compact" to="/workspace/pipeline">Inspect pipeline <ArrowUpRight size={15} /></Link></div>
      </aside>
    </div>
    {source && <SourceViewer key={source.id + source.page} source={source} close={() => setSource(undefined)} />}
  </div>
}
