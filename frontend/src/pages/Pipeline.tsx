import { useMemo, useState } from 'react'
import { Background, Controls, ReactFlow, type Edge, type Node } from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import { Activity, Clock, GitBranch } from 'lucide-react'
import { api } from '../store/api'
import { useAppSelector } from '../store/store'
import { Empty, ErrorNotice, Heading, Status } from '../components/ui'

const names = ['extraction','preprocessing','chunking','embedding','vector indexing','query processing',
  'retrieval','reranking','context assembly','generation','citation validation']
const edges: Edge[] = names.slice(1).map((name,i) => ({id:'next-'+name,source:names[i],target:name,type:'smoothstep'}))

export default function Pipeline() {
  const local = useAppSelector((s) => s.shell.trace)
  const active = useAppSelector((s) => s.shell.stage)
  const [selected, select] = useState('retrieval')
  const [traceId, setTraceId] = useState('')
  const data = api.useAnalyticsQuery(undefined, {pollingInterval:3000})
  const traces = data.data?.traces ?? []
  const trace = traceId ? traces.find((t) => t.id === traceId) : local || traces[0]
  const stage = trace?.stages.find((s) => s.name === selected)
  const nodes = useMemo(() => names.map((name,i): Node => {
    const recorded = trace?.stages.find((s) => s.name === name)
    const state = active === name ? 'running' : recorded ? recorded.status || 'completed' : 'unrecorded'
    return {id:name,position:{x:(i % 3) * 230,y:Math.floor(i/3) * 100},data:{label:<div className="flow-label"><strong>{name}</strong>
      <span>{recorded?.duration_ms !== undefined ? recorded.duration_ms.toFixed(1) + ' ms' : state}</span></div>},className:'flow-node ' + state + (selected === name ? ' selected' : ''),
      draggable:false,connectable:false}
  }), [trace, selected, active])
  return <div className="page"><Heading kicker="OBSERVABILITY" title="Pipeline Inspector">Inspect recorded stages, timings, retrieval options, and citation validation.</Heading>
    <ErrorNotice error={data.error} />
    <section className="panel panel-padding trace-controls"><label className="field">Execution trace<select value={traceId} onChange={(e) => setTraceId(e.target.value)}>
      <option value="">Latest available trace</option>{traces.map((t) => <option key={t.id} value={t.id}>{t.query.slice(0,85)}</option>)}</select></label>
      {trace?.total_duration_ms !== undefined && <span className="trace-time"><Clock size={18} />{trace.total_duration_ms.toFixed(1)} ms total</span>}
    </section>
    <div className="split-grid inspector-layout">
      <section className="panel"><div className="panel-head"><h2><GitBranch size={18} /> Pipeline graph</h2>{active && <Status value="running" />}</div>
        <div className="flow-graph"><ReactFlow fitView fitViewOptions={{padding:.16}} nodes={nodes} edges={edges} onNodeClick={(_,n) => select(n.id)}
          nodesConnectable={false} elementsSelectable minZoom={.3}>
          <Background color="var(--border)" gap={18} /><Controls showInteractive={false} />
        </ReactFlow></div>
        <div className="stage-buttons" aria-label="Select pipeline stage">{names.map((name) => <button className="button secondary compact" aria-pressed={selected === name} key={name} onClick={() => select(name)}>{name}</button>)}</div>
      </section>
      <aside className="panel inspector"><div className="panel-head"><h2><Activity size={18} /> Stage details</h2></div>
        {stage ? <div className="inspector-content"><h3 className="capitalize">{stage.name}</h3><Status value={stage.status || 'completed'} />
          <pre>{JSON.stringify(stage,null,2)}</pre></div> :
          <Empty title={active === selected ? 'Stage running' : 'No recorded execution'}>{trace ? 'This stage has no timing in the selected query trace.' : 'Run a query in AI Assistant to record a trace.'}</Empty>}
      </aside>
    </div>
  </div>
}
