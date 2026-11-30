import { lazy, Suspense, useMemo, useState } from 'react'
import { ArrowUpRight, Boxes, Crosshair, RotateCcw, Search } from 'lucide-react'
import { api } from '../store/api'
import type { Point } from '../store/types'
import { Empty, ErrorNotice, Heading, Loading } from '../components/ui'
import { SourceViewer, type SourceLocation } from '../components/SourceViewer'

const VectorCanvas = lazy(() => import('../components/VectorCanvas'))

export default function Vectors() {
  const [explicit, setExplicit] = useState('')
  const [compare, setCompare] = useState('')
  const [mode, setMode] = useState<'2D' | '3D' | 'Table'>('2D')
  const [input, setInput] = useState('')
  const [query, setQuery] = useState('')
  const [section, setSection] = useState('')
  const [selected, setSelected] = useState<Point>()
  const [source, setSource] = useState<SourceLocation>()
  const [reset, setReset] = useState(0)
  const [listLimit, setListLimit] = useState(40)
  const [search, searchState] = api.useSearchMutation()
  const indexes = api.useIndexesQuery(undefined, {pollingInterval:2500})
  const ready = indexes.data?.filter((i) => i.status === 'ready') ?? []
  const primary = ready.find((i) => i.id === explicit) || ready[0]
  const ids = primary ? [primary.id, ...(compare ? [compare] : [])] : []
  const projection = api.useProjectionQuery({ids,q:query,section}, {skip:!ids.length})
  const points = projection.currentData?.points ?? []
  const target = projection.currentData?.query ?? null
  const highlight = useMemo(() => new Set(searchState.data?.results.filter((r) => r.chunk.index_id && ids.includes(r.chunk.index_id))
    .map((r) => r.chunk.chunk_id)), [searchState.data, ids.join(',')])
  const span = Math.max(0.05, ...points.flatMap((p) => p.coordinates.slice(0,2).map(Math.abs)), ...(target?.slice(0,2).map(Math.abs) ?? []))
  const coords = (p: number[]) => [300 + 245 * p[0] / span, 185 - 140 * p[1] / span]
  const queryXY = target ? coords(target) : null
  const webgl = useMemo(() => {
    const context = document.createElement('canvas').getContext('webgl2')
    context?.getExtension('WEBGL_lose_context')?.loseContext()
    return Boolean(context)
  }, [])
  return <div className="page"><Heading kicker="EMBEDDINGS" title="Vector Explorer" action={<button className="button secondary" onClick={() => {setReset(reset+1);setSelected(undefined)}}><RotateCcw size={17} />Reset view</button>}>
    Explore real stored embeddings projected onto shared principal components.</Heading>
    <ErrorNotice error={indexes.error ?? projection.error ?? searchState.error} />
    {!ready.length ? indexes.isLoading ? <Loading /> :
      <section className="panel"><Empty title="No vectors to explore" target="/workspace/chunking" label="Build an index">Create an index to project its embeddings.</Empty></section> : <>
      <section className="panel"><div className="panel-padding vector-filters">
        <label className="field">Primary index<select value={primary?.id || ''} onChange={(e) => {setExplicit(e.target.value);setCompare('');setSelected(undefined);setQuery('')}}>
          {ready.map((i) => <option value={i.id} key={i.id}>{i.name}</option>)}</select></label>
        <label className="field">Compare compatible index<select value={compare} onChange={(e) => {setCompare(e.target.value);setSelected(undefined)}}>
          <option value="">No comparison</option>{ready.filter((i) => i.id !== primary.id && i.embedding_model === primary.embedding_model).map((i) =>
            <option value={i.id} key={i.id}>{i.name}</option>)}</select></label>
        <label className="field">Exact section title<input value={section} onChange={(e) => setSection(e.target.value)} placeholder="All sections" /></label>
        <form className="field" onSubmit={(e) => {e.preventDefault(); const current = input.trim();setQuery(current); if (current) void search({index_ids:ids,query:current});else searchState.reset()}}>
          <label htmlFor="vector-query">Query projection</label><div className="inline-form"><input id="vector-query" value={input} onChange={(e) => setInput(e.target.value)} maxLength={1000} placeholder="Project a question" /><button aria-label="Project query" className="icon-button"><Search size={17} /></button></div>
        </form>
      </div></section>
      <div className="split-grid inspector-layout">
        <section className="panel"><div className="panel-head"><h2><Boxes size={18} /> Embedding projection</h2>
          <div className="segmented">{(['2D','3D','Table'] as const).map((m) => <button key={m} aria-pressed={m === mode} disabled={m === '3D' && !webgl} onClick={() => setMode(m)}>{m}</button>)}</div></div>
          {projection.isFetching ? <Loading label="Projecting embeddings" /> : !points.length ? <Empty title="No vectors match">Change the section filter or select another index.</Empty> :
          mode === 'Table' ? <div className="row-list">{points.slice(0,listLimit).map((p) =>
            <button className="list-row" key={p.index_id+p.chunk_id} onClick={() => setSelected(p)}><span>{p.section_title || p.original_text.trim().slice(0,65)}</span>
              <small className="mono">{p.coordinates.map((v) => v.toFixed(2)).join(', ')}</small></button>)}
            {points.length > listLimit && <button className="button secondary compact" onClick={() => setListLimit(listLimit+40)}>Show more points</button>}</div> :
          mode === '3D' ? <div className="projection-3d"><Suspense fallback={<Loading label="Loading 3D view" />}><VectorCanvas
            key={reset} points={points} selected={selected} highlights={highlight} query={target} choose={setSelected} /></Suspense></div> :
          <div className="projection-2d">
            <svg viewBox="0 0 600 370" role="group" aria-label="Selectable PCA scatter plot">
              <defs><pattern id="vector-grid" width="30" height="30" patternUnits="userSpaceOnUse"><path d="M 30 0 L 0 0 0 30" fill="none" stroke="currentColor" strokeWidth=".6"/></pattern></defs>
              <rect x="0" y="0" width="600" height="370" fill="url(#vector-grid)" className="plot-grid" />
              <path d="M40 185H555M300 30V335" className="plot-axis" />
              <text x="540" y="173">PC1</text><text x="311" y="34">PC2</text>
              {points.map((p, i) => {const [x,y] = coords(p.coordinates);return <circle tabIndex={0} role="button" aria-label={'Inspect chunk ' + (i + 1)}
                key={p.index_id+p.chunk_id} cx={x} cy={y} r={selected === p ? 8 : 5}
                className={'dot ' + (selected === p ? 'picked ' : '') + (highlight.has(p.chunk_id) ? 'hit ' : '') + (p.index_id === compare ? 'compared' : '')}
                onClick={() => setSelected(p)} onKeyDown={(e) => {if (e.key === 'Enter' || e.key === ' ') {e.preventDefault();setSelected(p)}}} />})}
              {queryXY && <path d={`M${queryXY[0]-6} ${queryXY[1]}h12m-6 -6v12`} className="query-cross" aria-label="Projected query" />}
            </svg>
          </div>}
          <p className="plot-note">{points.length} projected vectors · PCA distances are approximate.
            {projection.currentData?.explained_variance.length ? ' Explained variance: ' + (projection.currentData.explained_variance.slice(0,mode === '2D' ? 2 : 3).reduce((a,b) => a+b,0)*100).toFixed(1) + '%.' : ''}</p>
        </section>
        <aside className="panel inspector"><div className="panel-head"><h2><Crosshair size={17} /> Selected vector</h2></div>
          {selected ? <div className="inspector-content"><h3>{selected.filename}</h3><p className="muted">{selected.section_title || selected.strategy_id}{selected.page_start ? ' · Page ' + selected.page_start : ''}</p>
            <pre>{selected.original_text}</pre><button className="button secondary compact" onClick={() => setSource({id:selected.document_id,page:selected.page_start || 1,label:selected.filename})}>Open source <ArrowUpRight size={15} /></button></div> :
            <Empty title="Select a point">Inspect its chunk text, section, and source page.</Empty>}</aside>
      </div>
    </>}
    {source && <SourceViewer key={source.id+source.page} source={source} close={() => setSource(undefined)} />}
  </div>
}
