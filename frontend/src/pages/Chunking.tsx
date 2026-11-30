import { useEffect, useRef, useState, type FormEvent } from 'react'
import { ArrowUpRight, Braces, Columns2, Database, Download, FileText, FlaskConical, Play, Save, Search } from 'lucide-react'
import { Link, useSearchParams } from 'react-router-dom'
import { toast } from 'sonner'
import { api } from '../store/api'
import type { Chunk, Parameter, Params, Preview } from '../store/types'
import { download, Empty, ErrorNotice, Heading, Loading, errorText, toCsv } from '../components/ui'

const sample = '# Access and equipment\n\nStaff must complete safety orientation before using shared equipment. Supervisors approve access to powered machinery.\n\n## Exceptions\n\nVisitors may enter designated areas with an escort. Visitors may never operate powered equipment.\n\n# Review\n\nOperations reviews this policy annually. Staff must report damaged equipment during their shift.'
type Experiment = {algorithms: string[]; configs: Record<string, Params>; text: string; docId: string}

function ParameterInput({param, value, change}: {param: Parameter; value: Params[string]; change: (next: Params[string]) => void}) {
  if (param.type === 'bool') return <label className="check-field"><input type="checkbox" checked={Boolean(value)} onChange={(e) => change(e.target.checked)} />{param.label}</label>
  if (param.type === 'select') return <label className="field">{param.label}<select value={String(value)} onChange={(e) => change(e.target.value)}>
    {param.options?.map((option) => <option key={option}>{option}</option>)}</select></label>
  if (param.type === 'text' || param.type === 'list') return <label className="field">{param.label}<input
    value={Array.isArray(value) ? value.join(', ') : String(value)} placeholder={param.type === 'text' ? 'Workspace default' : undefined}
    onChange={(e) => change(param.type === 'list' ? e.target.value.split(',').map((v) => v.trim()) : e.target.value)} /></label>
  return <div className="parameter"><label className="field">{param.label}<input type="number" value={Number.isFinite(value) ? Number(value) : ''}
    min={param.min} max={param.max} step="any" required onChange={(e) => change(e.target.valueAsNumber)} /></label>
    <input type="range" aria-label={param.label + ' slider'} min={param.min} max={param.max} step={param.step}
      value={Number(value)} onChange={(e) => change(e.target.valueAsNumber)} /></div>
}

function ChunkResults({preview, name, focus}: {preview: Preview; name: string; focus: (chunk: Chunk, preview: Preview) => void}) {
  const [query, setQuery] = useState('')
  const [limit, setLimit] = useState(35)
  const m = preview.metrics
  const chunks = preview.chunks.filter((c) => c.original_text.toLowerCase().includes(query.toLowerCase()))
  const distribution = Array.from({length: 10}, () => 0)
  for (const count of m.token_distribution) distribution[Math.min(9, Math.floor((count / Math.max(1, m.max_token_count)) * 10))]++
  const percent = (v: number) => (v * 100).toFixed(1) + '%'
  return <section className="panel result-panel">
    <div className="panel-head"><h2>{name}</h2><span className="mono muted">{m.processing_time_ms} ms</span></div>
    <div className="result-metrics">
      <div><span>Chunks</span><strong>{m.total_chunks}</strong></div><div><span>Mean tokens</span><strong>{m.avg_token_count}</strong></div>
      <div><span>Coverage</span><strong>{percent(m.source_coverage)}</strong></div><div><span>Overlap</span><strong>{percent(m.overlap_ratio)}</strong></div>
    </div>
    <details className="inline-details"><summary>Token distribution and metrics</summary>
      <div className="histogram" role="img" aria-label="Histogram of tokens per searchable chunk">
        {distribution.map((v,i) => <div key={i} title={v + ' chunks'} style={{height: Math.max(2, 80 * v / Math.max(1, ...distribution))}} />)}
      </div>
      <dl className="details"><div><dt>Min / median / max</dt><dd>{m.min_token_count} / {m.median_token_count} / {m.max_token_count}</dd></div>
        <div><dt>Duplicate content</dt><dd>{percent(m.duplicate_ratio)}</dd></div>
        <div><dt>Provider calls</dt><dd>{m.provider_calls}</dd></div><div><dt>Tokenizer</dt><dd>{m.tokenizer}</dd></div></dl>
    </details>
    <div className="filters"><label className="search-input"><Search size={16} /><input value={query} onChange={(e) => {setQuery(e.target.value); setLimit(35)}} placeholder="Search chunks" aria-label="Search chunks" /></label></div>
    {chunks.slice(0, limit).map((chunk, i) => <details className="chunk-row" key={chunk.chunk_id}>
      <summary><span className="mono">#{String(i+1).padStart(2,'0')}</span><span>{chunk.original_text.slice(0,85).trim()}</span><small>{chunk.token_count} tokens</small></summary>
      <div className="chunk-body"><pre>{chunk.original_text}</pre><p>{chunk.metadata.boundary_reason} · offsets {chunk.source_start_offset}–{chunk.source_end_offset}
        {chunk.page_start ? ' · page ' + chunk.page_start : ''}{chunk.parent_chunk_id ? ' · child chunk' : ''}
        {chunk.metadata.is_parent ? ' · parent context' : ''}</p><button className="button secondary compact" onClick={() => focus(chunk, preview)}>Highlight in source</button></div>
    </details>)}
    {!chunks.length && <Empty title="No chunks found">Try another search or source passage.</Empty>}
    {chunks.length > limit && <div className="panel-padding"><button className="button secondary compact" onClick={() => setLimit(limit + 35)}>Show more chunks</button></div>}
    <div className="panel-padding actions start">
      <button className="button secondary compact" onClick={() => download(preview.strategy_id + '.json', JSON.stringify(preview, null, 2))}><Braces size={15} />JSON</button>
      <button className="button secondary compact" onClick={() => download(preview.strategy_id + '.csv', toCsv([
        ['Chunk ID','Start','End','Page','Tokens','Source'], ...preview.chunks.map((c) => [c.chunk_id,c.source_start_offset,c.source_end_offset,c.page_start,c.token_count,c.original_text]),
      ]), 'text/csv')}><Download size={15} />CSV</button></div>
  </section>
}


function SourceHighlight({selected, preview}: {selected: Chunk; preview: Preview}) {
  const chars = Array.from(preview.source_text)
  const a = selected.source_start_offset, b = selected.source_end_offset
  const overlapping = preview.chunks.filter((c) => !c.metadata.is_parent && c.chunk_id !== selected.chunk_id &&
    c.source_end_offset > a && c.source_start_offset < b)
  const cuts = [...new Set([a,b,...overlapping.flatMap((c) => [Math.max(a,c.source_start_offset),Math.min(b,c.source_end_offset)])])]
    .sort((x,y) => x - y)
  return <><p className="plot-note">Highlighted text belongs to the selected chunk{overlapping.length ? '. Underlined text also appears in another searchable chunk.' : '.'}</p>
    <pre>{chars.slice(Math.max(0,a-140),a).join('')}{cuts.slice(0,-1).map((start,i) => {
      const end = cuts[i+1]
      const overlap = overlapping.some((c) => c.source_start_offset <= start && c.source_end_offset >= end)
      return <mark className={overlap ? 'highlight-overlap' : undefined} key={start}>{chars.slice(start,end).join('')}</mark>
    })}{chars.slice(b,b+140).join('')}</pre></>
}

export default function Chunking() {
  const [url] = useSearchParams()
  const [text, setText] = useState(sample)
  const [docId, setDocId] = useState(url.get('document') ?? '')
  const [algorithms, setAlgorithms] = useState(['section_aware'])
  const [configs, setConfigs] = useState<Record<string, Params>>({})
  const [tab, setTab] = useState('section_aware')
  const [result, setResult] = useState<Preview[]>([])
  const [savedExperiment, setSavedExperiment] = useState(() => localStorage.getItem('axiom-experiment'))
  const [error, setError] = useState<unknown>()
  const [active, setActive] = useState<{chunk: Chunk; preview: Preview}>()
  const boundary = useRef<HTMLElement>(null)
  useEffect(() => {
    if (active) {boundary.current?.focus({preventScroll:true}); boundary.current?.scrollIntoView({block:'center'})}
  }, [active])
  const docs = api.useDocsQuery(undefined, {refetchOnMountOrArgChange: true})
  const strategies = api.useStrategiesQuery()
  const {data: settings} = api.useSettingsQuery()
  const [preview, previewState] = api.usePreviewMutation()
  const [compare, compareState] = api.useCompareMutation()
  const [build, buildState] = api.useCreateIndexMutation()
  const description = strategies.data?.find((s) => s.id === tab)
  const busy = previewState.isLoading || compareState.isLoading
  const sources = docs.data?.filter((d) => d.status === 'completed') ?? []
  const execute = async (event: FormEvent) => {
    event.preventDefault()
    setError(undefined)
    setActive(undefined)
    const source = docId ? {document_id: docId} : {text}
    try {
      const next = algorithms.length === 1 ? [await preview({...source, strategy_id: algorithms[0], params: configs[algorithms[0]] ?? {}}).unwrap()] :
        Object.values(await compare({...source, strategy_ids: algorithms, params: configs}).unwrap())
      setResult(next)
    } catch (e) {setError(e)}
  }
  const buildIndex = async () => {
    setError(undefined)
    try {
      await build({document_id: docId, strategy_id: tab, params: configs[tab] ?? {}}).unwrap()
      toast.success('Index build queued', {description:'Track its progress in the Knowledge Base.'})
    } catch (e) {setError(e)}
  }
  const chose = (strategy: string) => {setAlgorithms([strategy]); setTab(strategy)}
  const add = (strategy: string) => {if (strategy && algorithms.length < 4) {setAlgorithms([...algorithms, strategy]); setTab(strategy)}}
  const options = strategies.data ?? []
  return <div className="page">
    <Heading kicker="EXPERIMENTS" title="Chunking Lab" action={<button className="button secondary" onClick={() => {
      const saved = JSON.stringify({algorithms, configs, text, docId})
      localStorage.setItem('axiom-experiment', saved)
      setSavedExperiment(saved)
      toast.success('Experiment saved locally')
    }}><Save size={17} />Save experiment</button>}>Inspect actual chunk boundaries, tune parameters, and build independent indexes.</Heading>
    <ErrorNotice error={error ?? strategies.error ?? docs.error} />
    <form className="split-grid lab-controls" onSubmit={(e) => void execute(e)}>
      <section className="panel"><div className="panel-head"><h2><FileText size={17} /> Source</h2>
        {savedExperiment && <button className="button secondary compact" type="button" onClick={() => {
          try {
            const saved: Experiment = JSON.parse(savedExperiment)
            setAlgorithms(saved.algorithms); setConfigs(saved.configs); setText(saved.text); setDocId(saved.docId); setTab(saved.algorithms[0])
          } catch {toast.error('Saved experiment could not be loaded')}
        }}>Load saved</button>}</div>
        <div className="panel-padding stack"><label className="field">Document<select value={docId} onChange={(e) => setDocId(e.target.value)}>
          <option value="">Paste sample text</option>{sources.map((d) => <option key={d.id} value={d.id}>{d.filename}</option>)}</select></label>
          {!docId ? <label className="field">Sample text<textarea rows={9} maxLength={100000} value={text} onChange={(e) => setText(e.target.value)} /></label> :
            <div className="source-selected"><FileText size={22} /><strong>{sources.find((d) => d.id === docId)?.filename || 'Selected document'}</strong><Link to="/workspace/library">Open Knowledge Base <ArrowUpRight size={15} /></Link></div>}</div>
      </section>
      <section className="panel"><div className="panel-head"><h2><FlaskConical size={17} /> Configuration</h2><span className="mono muted">{options.length} strategies</span></div>
        <div className="panel-padding stack">
          <label className="field">Primary strategy<select value={algorithms[0]} onChange={(e) => chose(e.target.value)}>
            {options.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}</select></label>
          <div className="actions start">{algorithms.map((id) => <button type="button" className={'button compact ' + (tab === id ? 'selected-button' : 'secondary')} key={id}
            onClick={() => setTab(id)} aria-pressed={tab === id}>{options.find((s) => s.id === id)?.name ?? id}</button>)}</div>
          {algorithms.length < 4 && <label className="field"><span><Columns2 size={14} /> Compare another strategy</span>
            <select value="" onChange={(e) => add(e.target.value)}><option value="">Choose an additional strategy</option>{options.filter((s) => !algorithms.includes(s.id)).map((s) => <option value={s.id} key={s.id}>{s.name}</option>)}</select></label>}
          {description && <><p className="muted">{description.description}</p>
            {(description.requires_embedding || description.requires_llm) && <p className="notice">
              {description.requires_embedding ? 'Uses the configured embedding model for boundary detection.' : 'Uses the configured generator when available, with a labeled sentence fallback.'}
              {settings?.external_document_processing && ' Remote provider calls may send source content and incur charges.'}</p>}
            <div className="parameter-grid">{description.params.map((p) => {
              const method = configs[tab]?.breakpoint_method
              const actual = p.name === 'threshold' && (method === 'std' || method === 'iqr') ? {...p, max: 10, min: 0, step: .1, default: method === 'std' ? 2 : 1.5} : p
              return <ParameterInput key={tab + p.name} param={actual} value={configs[tab]?.[p.name] ?? actual.default} change={(value) =>
                setConfigs((current) => {
                  const next = {...current[tab], [p.name]: value}
                  if (p.name === 'breakpoint_method') delete next.threshold
                  return {...current, [tab]: next}
                })} />
            })}</div></>}
          <div className="actions start"><button className="button primary" disabled={busy || (!docId && !text.trim()) || !options.length}><Play size={17} />{algorithms.length > 1 ? 'Compare chunks' : 'Preview chunks'}</button>
            <button type="button" className="button secondary" disabled={!docId || buildState.isLoading || !options.length} onClick={() => void buildIndex()}><Database size={17} />Build index</button></div>
        </div>
      </section>
    </form>
    {busy && <Loading label="Computing chunk boundaries" />}
    {active && <section ref={boundary} tabIndex={-1} className="panel source-highlight">
      <div className="panel-head"><h2>Source boundary</h2><button className="button secondary compact" onClick={() => setActive(undefined)}>Close</button></div>
      <SourceHighlight selected={active.chunk} preview={active.preview} />
    </section>}
    {result.length ? <div className={'chunk-results ' + (result.length > 1 ? 'comparison' : '')}>{result.map((r) =>
      <ChunkResults key={r.strategy_id} preview={r} name={options.find((s) => s.id === r.strategy_id)?.name ?? r.strategy_id}
        focus={(chunk, preview) => setActive({chunk, preview})} />)}</div> : !busy && <section className="panel"><Empty title="No preview yet">Select a strategy and run a preview to see its chunks.</Empty></section>}
  </div>
}
