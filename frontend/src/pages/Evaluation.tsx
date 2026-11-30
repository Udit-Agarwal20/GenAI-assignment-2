import { useState } from 'react'
import { ArrowDown, Braces, ChartNoAxesCombined, Download, FileJson, Play } from 'lucide-react'
import { useSearchParams } from 'react-router-dom'
import { toast } from 'sonner'
import { api } from '../store/api'
import type { Example } from '../store/types'
import { Empty, ErrorNotice, Heading, Loading, Status, download, errorText, formatBytes, toCsv } from '../components/ui'

const columns = [['recall','Recall'],['precision','Precision'],['hit_rate','Hit rate'],['mrr','MRR'],['ndcg','nDCG'],['evidence_coverage','Coverage']] as const
const exampleTemplate = [{question:'Replace with a question about the selected document',expected_answer:'',category:'factual',evidence:[{start:0,end:30,page:1}]}]

export default function Evaluation() {
  const [url,setUrl] = useSearchParams()
  const [ids,setIds] = useState<string[]>([])
  const [name,setName] = useState('Retrieval benchmark')
  const [json,setJson] = useState('')
  const [k,setK] = useState(5)
  const [mode,setMode] = useState('hybrid')
  const [rerank,setRerank] = useState(false)
  const [answers,setAnswers] = useState(false)
  const [sort,setSort] = useState('recall')
  const [error,setError] = useState<unknown>()
  const indexes = api.useIndexesQuery(undefined,{pollingInterval:2500})
  const evaluations = api.useEvaluationsQuery(undefined,{pollingInterval:2000})
  const [run, progress] = api.useEvaluateMutation()
  const [loadRun] = api.useLazyEvaluationQuery()
  const {data: settings} = api.useSettingsQuery()
  const ready = indexes.data?.filter((i) => i.status === 'ready') || []
  const first = ready.find((i) => i.id === ids[0])
  const result = evaluations.data?.find((r) => r.id === url.get('run')) || evaluations.data?.[0]
  const rows = [...(result?.results?.leaderboard ?? [])].sort((a,b) =>
    sort === 'p50_ms' ? (a.p50_ms ?? Infinity) - (b.p50_ms ?? Infinity) : (b.metrics[sort] ?? -1) - (a.metrics[sort] ?? -1))
  const pct = (v: number | undefined) => v == null ? '—' : (v*100).toFixed(1)+'%'
  async function submit() {
    setError(undefined)
    try {
      const decoded: Example[] | {examples:Example[]} = JSON.parse(json)
      const examples = Array.isArray(decoded) ? decoded : decoded.examples
      if (!Array.isArray(examples) || !examples.length) throw new Error('Import an array of benchmark questions.')
      const next = await run({index_ids:ids,name,examples,top_k:k,mode,rerank,evaluate_answers:answers}).unwrap()
      setUrl({run:next.evaluation.id})
      toast.success('Benchmark queued')
    } catch (e) {setError(e instanceof SyntaxError ? new Error('Import valid benchmark JSON.') : e)}
  }
  return <div className="page"><Heading kicker="BENCHMARKS" title="Evaluation Studio">Compare retrieval against the same annotated source spans and settings.</Heading>
    <ErrorNotice error={error ?? indexes.error ?? evaluations.error} />
    <div className="split-grid lab-controls">
      <section className="panel"><div className="panel-head"><h2><FileJson size={18} /> Benchmark dataset</h2>
        <button className="button secondary compact" onClick={() => download('axiom-benchmark-template.json',JSON.stringify(exampleTemplate,null,2))}><Download size={15} />Template</button></div>
        <div className="panel-padding stack"><label className="field">Name<input value={name} maxLength={100} onChange={(e) => setName(e.target.value)} /></label>
          <label className="field">Import benchmark JSON<input type="file" accept="application/json,.json" onChange={(e) => {
            const file = e.target.files?.[0]; if (file && file.size <= 1_000_000) void file.text().then(setJson); else if (file) setError(new Error('Dataset exceeds 1 MB.'))
          }} /></label>
          <label className="field">Benchmark examples<textarea rows={6} placeholder='[{"question":"…","evidence":[{"start":0,"end":30}]}]' value={json} onChange={(e) => setJson(e.target.value)} maxLength={1_000_000} /></label>
          <p className="muted">Offsets refer to the extracted source text. Questions without annotated evidence are measured for latency only.</p></div>
      </section>
      <section className="panel"><div className="panel-head"><h2><ChartNoAxesCombined size={18} /> Run configuration</h2></div>
        <form className="panel-padding stack" onSubmit={(e) => {e.preventDefault();void submit()}}>
          {!ready.length ? <Empty title="No ready indexes" target="/workspace/chunking" label="Open Chunking Lab">Build indexes for the same document version.</Empty> :
            <fieldset className="index-selection"><legend>Indexes to compare</legend>{ready.map((idx) =>
              <label className="check-field" key={idx.id}><input type="checkbox" checked={ids.includes(idx.id)}
                disabled={!ids.includes(idx.id) && ((!!first && (first.document_id !== idx.document_id || first.embedding_model !== idx.embedding_model)) || ids.length >= 12)}
                onChange={(e) => setIds(e.target.checked ? [...ids,idx.id] : ids.filter((id) => id !== idx.id))} />{idx.name}</label>)}</fieldset>}
          <div className="parameter-grid"><label className="field">Retrieval mode<select value={mode} onChange={(e) => setMode(e.target.value)}>
            <option value="hybrid">Hybrid</option><option value="dense">Dense</option><option value="lexical">Lexical</option><option value="faiss">FAISS dense baseline</option></select></label>
            <label className="field">Top K<input type="number" min={1} max={30} value={k} onChange={(e) => setK(e.target.valueAsNumber || 1)} required /></label></div>
          <label className="check-field"><input type="checkbox" checked={rerank} disabled={!settings?.reranker_model} onChange={(e) => setRerank(e.target.checked)} />Cross-encoder reranking</label>
          <label className="check-field"><input type="checkbox" checked={answers} disabled={!settings?.generation_enabled} onChange={(e) => setAnswers(e.target.checked)} />Evaluate answer citations and abstention</label>
          {answers && <p className="notice">Generation is limited to 18 index/question pairs. Exact answer match is a literal comparison. Review answers in the JSON export.</p>}
          <button className="button primary" disabled={!json.trim() || !name.trim() || !ids.length || progress.isLoading}><Play size={16} />Run benchmark</button>
        </form></section>
    </div>
    <section className="panel evaluation-results">
      <div className="panel-head"><h2>Retrieval leaderboard</h2>
        {result && <div className="actions"><Status value={result.status} /><button className="button secondary compact" onClick={() => loadRun(result.id).unwrap().then((data) =>
            download('axiom-benchmark.json',JSON.stringify(data,null,2))).catch((e) => toast.error(errorText(e)))}><Braces size={15} />JSON</button>
          <button className="button secondary compact" onClick={() => download('axiom-benchmark.csv',toCsv([['Strategy',...columns.map(([,label]) => label),'P50 ms','P95 ms','Failed'],
            ...rows.map((r) => [r.strategy_id,...columns.map(([key]) => r.metrics[key]),r.p50_ms,r.p95_ms,r.failed])]),'text/csv')}><Download size={15} />CSV</button></div>}
      </div>
      <div className="filters"><label className="field">Saved run<select value={result?.id ?? ''} onChange={(e) => setUrl({run:e.target.value})}>
        <option value="">Select a run</option>{evaluations.data?.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}</select></label></div>
      {result?.status === 'pending' || result?.status === 'running' ? <Loading label="Benchmark processing" /> :
        !rows.length ? <Empty title="No completed benchmark results">Import a dataset and run it against one or more ready indexes.</Empty> :
        <><div className="table-scroll"><table><thead><tr><th scope="col">Strategy</th>{columns.map(([key,label]) => <th key={key} scope="col">
          <button onClick={() => setSort(key)}>{label}{sort === key && <ArrowDown size={13} />}</button></th>)}
          <th scope="col"><button onClick={() => setSort('p50_ms')}>P50{sort === 'p50_ms' && <ArrowDown size={13} />}</button></th><th scope="col">P95</th><th scope="col">Failures</th></tr></thead>
          <tbody>{rows.map((r) => <tr key={r.index_id}><th scope="row">{r.strategy_id.replaceAll('_',' ')}<small>{r.scored_examples} scored · {formatBytes(r.index_size_bytes)}</small></th>
            {columns.map(([key]) => <td key={key}>{pct(r.metrics[key])}</td>)}<td>{r.p50_ms == null ? '—' : r.p50_ms + ' ms'}</td>
            <td>{r.p95_ms == null ? '—' : r.p95_ms + ' ms'}</td><td>{r.failed}</td></tr>)}</tbody></table></div>
          <div className="panel-padding benchmark-bars"><h3>Recall@{result?.results?.top_k}</h3>{rows.filter((r) => r.metrics.recall != null).map((r) =>
            <div className="benchmark-bar" key={r.index_id}><span>{r.strategy_id.replaceAll('_',' ')}</span>
              <span className="benchmark-track"><i style={{width:pct(r.metrics.recall)}} /></span><strong>{pct(r.metrics.recall)}</strong></div>)}</div></>}
    </section>
  </div>
}
