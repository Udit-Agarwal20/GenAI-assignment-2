import { ArrowRight, ArrowUpRight, BookOpen, ChartNoAxesCombined, FileStack, FlaskConical, Layers3,
  MessageSquare, Network, Plus, Timer } from 'lucide-react'
import { Link } from 'react-router-dom'
import { api } from '../store/api'
import { Empty, ErrorNotice, Heading, Loading, Status, formatBytes } from '../components/ui'

const workbench = [
  {title:'Ask your documents', text:'Query one or more indexes and inspect the evidence behind the answer.', to:'assistant', icon:MessageSquare},
  {title:'Compare chunking', text:'Explore real boundaries and configure how documents are indexed.', to:'chunking', icon:FlaskConical},
  {title:'Run an evaluation', text:'Measure retrieval quality against annotated source passages.', to:'evaluation', icon:ChartNoAxesCombined},
]
export default function Overview() {
  const {data, isLoading, error} = api.useAnalyticsQuery(undefined, {pollingInterval: 3500})
  const {data: settings} = api.useSettingsQuery()
  const {data: runs} = api.useEvaluationsQuery()
  const best = (runs ?? []).flatMap((r) => r.results?.leaderboard ?? [])
    .filter((r) => r.scored_examples > 0 && !r.failed).sort((a, b) => b.metrics.recall - a.metrics.recall)[0]
  const hasIndex = Boolean(data?.ready_indexes)
  const cards = [
    {label:'Documents', icon:BookOpen, value:data?.document_count, note:data ? data.indexed_documents + ' indexed' : 'Uploaded sources'},
    {label:'Searchable chunks', icon:Layers3, value:data?.total_chunks, note:data ? data.ready_indexes + ' ready indexes' : 'Across ready indexes'},
    {label:'Chunking strategies', icon:Network, value:data?.strategies, note:'Available in the lab'},
    {label:'Retrieval latency', icon:Timer, value:data?.median_retrieval_ms == null ? '—' : Math.round(data.median_retrieval_ms) + ' ms', note:'Median of recent queries'},
  ]
  return <div className="page">
    <Heading kicker="WORKSPACE" title="Workspace overview" action={<Link className="button primary" to="/workspace/library?upload=1"><Plus size={18} />Add document</Link>}>
      Review your sources, indexes, and recent activity.
    </Heading>
    <ErrorNotice error={error} />{isLoading && <Loading />}
    <div className="metric-grid">{cards.map(({label, icon:Icon, value, note}) => <article className="metric-card" key={label}>
      <div><span>{label}</span><Icon size={17} /></div><strong>{value ?? '—'}</strong><small>{note}</small>
    </article>)}</div>
    <section className="overview-feature">
      <div><p className="eyebrow">{hasIndex ? 'AI ASSISTANT' : 'KNOWLEDGE BASE'}</p>
        <h2>{hasIndex ? 'Ask your indexed sources.' : 'Start with a source.'}</h2>
        <p>{hasIndex ? 'Choose an index, ask a question, and open the retrieved passages.' : 'Upload a document to preview its chunks and build a searchable index.'}</p>
        <Link className="button primary" to={hasIndex ? '/workspace/assistant' : '/workspace/library'}>
          {hasIndex ? 'Open AI Assistant' : 'Open Knowledge Base'} <ArrowRight size={17} /></Link></div>
      <div className="overview-graphic" aria-hidden="true"><div /><div /><div /><FileStack size={46} strokeWidth={1} /></div>
    </section>
    <div className="section-heading"><h2>Workbench</h2></div>
    <div className="workbench-grid">{workbench.map(({title,text,to,icon:Icon}) => <Link to={'/workspace/' + to} className="workbench-card" key={to}>
      <span className="workbench-icon"><Icon size={20} /></span><ArrowUpRight className="card-arrow" size={17} /><h3>{title}</h3><p>{text}</p></Link>)}</div>
    <div className="split-grid overview-bottom">
      <section className="panel"><div className="panel-head"><h2>Processing activity</h2></div>{data?.jobs.length ?
        <div className="row-list">{data.jobs.map((job) => <div className="list-row" key={job.id}><span>{job.progress?.message || job.type}</span><Status value={job.status} /></div>)}</div> :
        <Empty title="No processing activity">Upload a source to start a job.</Empty>}</section>
      <section className="panel"><div className="panel-head"><h2>Workspace activity</h2></div><div className="row-list">
        <div className="list-row"><span>Questions asked</span><strong>{data?.query_count ?? '—'}</strong></div>
        <div className="list-row"><span>Local index storage</span><strong>{formatBytes(data?.storage_bytes)}</strong></div>
        <div className="list-row"><span>Generation</span><strong>{settings?.generation_enabled ? settings.generation_model : 'Disabled'}</strong></div>
        <div className="list-row"><span>Best measured recall</span><strong>{best ? (best.metrics.recall * 100).toFixed(1) + '%' : '—'}</strong></div>
        {data?.conversations.slice(0,3).map((c) => <Link key={c.id} className="list-row" to={'/workspace/assistant?conversation=' + c.id}><span>{c.title}</span><ArrowUpRight size={16} /></Link>)}
        {data?.evaluations.slice(0,3).map((r) => <Link key={r.id} className="list-row" to={'/workspace/evaluation?run=' + r.id}>
          <span>{r.name}</span><Status value={r.status} /></Link>)}
      </div></section>
    </div>
  </div>
}
