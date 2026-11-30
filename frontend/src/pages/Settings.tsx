import { useState } from 'react'
import { toast } from 'sonner'
import { Database, Monitor, ShieldCheck, SunMoon } from 'lucide-react'
import { api } from '../store/api'
import { setTheme, toggleSidebar, useAppDispatch, useAppSelector } from '../store/store'
import { ErrorNotice, Heading, Loading } from '../components/ui'

export default function Settings() {
  const {theme, collapsed} = useAppSelector((state) => state.shell)
  const dispatch = useAppDispatch()
  const config = api.useSettingsQuery()
  const s = config.data
  const [save, saving] = api.usePreferencesMutation()
  const [retrieval, setRetrieval] = useState<number>()
  const [context, setContext] = useState<number>()
  return <div className="page"><Heading kicker="CONFIGURATION" title="Settings">Manage your workspace appearance and review the active backend configuration.</Heading>
    <ErrorNotice error={config.error} />{config.isLoading && <Loading />}
    <div className="split-grid">
      <section className="panel"><div className="panel-head"><h2><Monitor size={19} /> Appearance</h2></div><div className="panel-padding stack">
        <label className="field"><span><SunMoon size={16} /> Theme</span><select value={theme} onChange={(e) => dispatch(setTheme(e.target.value as 'dark'|'light'))}><option value="dark">Obsidian</option><option value="light">Ivory</option></select></label>
        <label className="check-field"><input type="checkbox" checked={collapsed} onChange={() => dispatch(toggleSidebar())} />Collapse desktop navigation</label>
      </div></section>
      <section className="panel"><div className="panel-head"><h2><Database size={18} /> Models and storage</h2></div><div className="panel-padding">
        {s && <dl className="details"><div><dt>Generation provider</dt><dd>{s.llm_provider}</dd></div><div><dt>Generation model</dt><dd>{s.generation_model || 'Disabled'}</dd></div>
          <div><dt>Embedding provider</dt><dd>{s.embedding_provider}</dd></div><div><dt>Embedding model</dt><dd>{s.embedding_model}</dd></div>
          <div><dt>Cross-encoder</dt><dd>{s.reranker_model || 'Disabled'}</dd></div><div><dt>Vector storage</dt><dd>Qdrant ({s.qdrant_mode})</dd></div>
          <div><dt>PDF OCR</dt><dd>{s.ocr_enabled ? 'Enabled' : 'Disabled'}</dd></div><div><dt>Upload limit</dt><dd>{s.max_upload_size_mb} MB</dd></div>
          <div><dt>Context budget</dt><dd>{s.max_context_tokens} reference tokens</dd></div><div><dt>Default retrieval count</dt><dd>{s.default_retrieval_k}</dd></div></dl>}
        <p className="muted">Change backend providers in <code>backend/.env</code> and restart the API.</p>
      </div></section>
    </div>
    {s && <section className="panel"><div className="panel-head"><h2>Retrieval defaults</h2></div>
      <form className="panel-padding stack" onSubmit={(event) => {
        event.preventDefault()
        void save({default_retrieval_k:retrieval ?? s.default_retrieval_k,max_context_tokens:context ?? s.max_context_tokens})
          .unwrap().then(() => toast.success('Retrieval defaults saved')).catch(() => undefined)
      }}>
        <div className="parameter-grid">
          <label className="field">Default retrieval count<input type="number" min={1} max={40} required value={retrieval === undefined ? s.default_retrieval_k : Number.isFinite(retrieval) ? retrieval : ''} onChange={(e) => setRetrieval(e.target.valueAsNumber)} /></label>
          <label className="field">Context budget (reference tokens)<input type="number" min={256} max={16000} required value={context === undefined ? s.max_context_tokens : Number.isFinite(context) ? context : ''} onChange={(e) => setContext(e.target.valueAsNumber)} /></label>
        </div>
        <ErrorNotice error={saving.error} />
        <div className="actions start"><button className="button primary" disabled={saving.isLoading}>Save retrieval defaults</button></div>
      </form>
    </section>}
    <section className="panel privacy"><div className="panel-head"><h2><ShieldCheck size={19} /> Privacy</h2></div><div className="panel-padding">
      <p>This workspace uses single-user, loopback access. Keep the API private.</p>
      <p>{s?.external_document_processing ? 'Your current configuration may send queries, documents, or embeddings to a remote provider.' :
        'Configured local models process document content on your machine.'}</p></div></section>
  </div>
}
