import { useEffect, useRef, useState } from 'react'
import { ArrowUpRight, BookOpen, File, FileText, Folder, RefreshCw, Search, Trash2, UploadCloud, X } from 'lucide-react'
import { Link, useSearchParams } from 'react-router-dom'
import { toast } from 'sonner'
import { api } from '../store/api'
import type { DocumentRecord } from '../store/types'
import { Confirm, Empty, ErrorNotice, Heading, Loading, Status, errorText, formatBytes, prettyDate } from '../components/ui'
import { SourceViewer, type SourceLocation } from '../components/SourceViewer'

export default function Library() {
  const [url] = useSearchParams()
  const [query, setQuery] = useState('')
  const [collection, setCollection] = useState('')
  const [destination, setDestination] = useState('default')
  const [selected, setSelected] = useState('')
  const [source, setSource] = useState<SourceLocation>()
  const [dragging, setDragging] = useState(false)
  const [uploadError, setUploadError] = useState<unknown>()
  const input = useRef<HTMLInputElement>(null)
  const dropzone = useRef<HTMLButtonElement>(null)
  const docs = api.useDocsQuery(undefined, {pollingInterval: 1800})
  const indexes = api.useIndexesQuery(undefined, {pollingInterval: 1800})
  const listed = docs.data?.find((doc) => doc.id === selected)
  const detail = api.useDocumentQuery(selected, {skip: !selected, pollingInterval: 1800})
  const jobs = api.useJobsQuery(undefined, {pollingInterval: 1800})
  const {data: settings} = api.useSettingsQuery()
  const [upload, uploading] = api.useUploadMutation()
  const [process] = api.useProcessMutation()
  const [deleteDocument] = api.useDeleteDocumentMutation()
  const [deleteIndex] = api.useDeleteIndexMutation()
  const [cancel] = api.useCancelMutation()
  useEffect(() => {if (url.has('upload')) dropzone.current?.focus()}, [url])
  const filtered = docs.data?.filter((d) => (!collection || d.collection === collection) &&
    d.filename.toLowerCase().includes(query.toLowerCase())) || []
  const collections = [...new Set(docs.data?.map((d) => d.collection) ?? [])]
  const selectedIndexes = indexes.data?.filter((i) => i.document_id === selected) ?? []

  async function addFiles(files: FileList | File[]) {
    setUploadError(undefined)
    for (const file of Array.from(files).slice(0, 10)) {
      if (!/\.(pdf|txt|md|markdown|docx)$/i.test(file.name)) {setUploadError(new Error('Choose a PDF, TXT, Markdown, or DOCX file.')); continue}
      if (settings && file.size > settings.max_upload_size_mb * 1024 ** 2) {setUploadError(new Error('File exceeds the upload limit.')); continue}
      const form = new FormData()
      form.set('file', file)
      form.set('collection', destination)
      try {
        const result = await upload(form).unwrap()
        setSelected(result.document.id)
        toast.success('Document queued')
      } catch (error) {setUploadError(error)}
    }
    if (input.current) input.current.value = ''
  }
  function open(doc: DocumentRecord) {setSource({id:doc.id, page:1, label:doc.filename})}

  return <div className="page">
    <Heading kicker="DOCUMENTS" title="Knowledge Base" action={<button className="button primary" onClick={() => input.current?.click()}><UploadCloud size={18} />Upload documents</button>}>
      Manage your sources, collections, and searchable indexes.
    </Heading>
    <div className="split-grid inspector-layout">
      <div className="stack">
        <section className="panel upload-panel">
          <input type="file" ref={input} hidden multiple accept=".pdf,.txt,.md,.markdown,.docx" onChange={(e) => {if (e.target.files) void addFiles(e.target.files)}} aria-label="Upload files" />
          <button ref={dropzone} type="button" className={'dropzone ' + (dragging ? 'dragging' : '')} onClick={() => input.current?.click()}
            onDragOver={(e) => {e.preventDefault(); setDragging(true)}} onDragLeave={() => setDragging(false)}
            onDrop={(e) => {e.preventDefault(); setDragging(false); void addFiles(e.dataTransfer.files)}} disabled={uploading.isLoading}>
            <span className="empty-icon"><UploadCloud size={23} /></span><strong>{uploading.isLoading ? 'Uploading…' : 'Drop files here or browse'}</strong>
            <span>PDF, TXT, Markdown, DOCX{settings ? ' · Up to ' + settings.max_upload_size_mb + ' MB per file' : ''}</span>
          </button>
          <label className="collection-input"><Folder size={15} />Collection <input value={destination} maxLength={80} onChange={(e) => setDestination(e.target.value)} /></label>
          <ErrorNotice error={uploadError} />
        </section>
        <section className="panel">
          <div className="panel-head"><h2>Document library</h2><span className="mono muted">{filtered.length} sources</span></div>
          <div className="filters"><label className="search-input"><Search size={17} /><input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search documents" aria-label="Search documents" /></label>
            <select value={collection} onChange={(e) => setCollection(e.target.value)} aria-label="Filter by collection"><option value="">All collections</option>{collections.map((c) => <option key={c}>{c}</option>)}</select></div>
          <ErrorNotice error={docs.error} />{docs.isLoading ? <Loading /> : filtered.length ?
          <div className="row-list">{filtered.map((doc) => <button className={'list-row document-row ' + (selected === doc.id ? 'selected' : '')} key={doc.id} onClick={() => setSelected(doc.id)}>
            <span className="doc-icon"><FileText size={19} /></span><span className="doc-title"><strong>{doc.filename}</strong><small>{doc.collection} · {formatBytes(doc.file_size)} · {prettyDate(doc.created_at)}</small></span>
            <Status value={doc.status} /><ArrowUpRight className="row-arrow" size={16} /></button>)}</div> :
          <Empty title={query || collection ? 'No matching documents' : 'Your library is empty'}>Upload a source to get started.</Empty>}
        </section>
      </div>
      <aside className="panel inspector">
        <div className="panel-head"><h2><BookOpen size={18} /> Source details</h2>{selected && <button className="icon-button" aria-label="Close source details" onClick={() => setSelected('')}><X size={17} /></button>}</div>
        <ErrorNotice error={detail.error} />
        {!selected ? <Empty title="Select a document">Preview its content and manage its indexes.</Empty> : detail.isLoading ? <Loading /> : listed?.status === 'deleting' ? <div className="inspector-content">
          <p>{listed.error_message || 'Document deletion is in progress.'}</p>
          <Confirm title="Retry document deletion?" onConfirm={() => deleteDocument(selected).unwrap().then(() => {setSelected(''); toast.success('Document deleted')}).catch((e) => toast.error(errorText(e)))}
            trigger={<button className="button secondary compact">Retry deletion</button>}>Resume removal of the file, indexes, and derived evidence.</Confirm>
        </div> : detail.data && <>
          <div className="inspector-content"><span className="doc-icon big"><File size={23} /></span><h3>{detail.data.filename}</h3>
            <Status value={detail.data.status} /><dl className="details">
              <div><dt>Collection</dt><dd>{detail.data.collection}</dd></div><div><dt>Pages</dt><dd>{detail.data.page_count ?? '—'}</dd></div>
              <div><dt>Searchable chunks</dt><dd>{detail.data.chunk_count ?? 0}</dd></div>
              <div><dt>Version</dt><dd title={detail.data.document_version}>{detail.data.document_version.slice(0, 10)}</dd></div>
            </dl>
            {detail.data.error_message && <p className="notice danger">{detail.data.error_message}</p>}
            <div className="actions start">{detail.data.status === 'completed' && <><button className="button secondary compact" onClick={() => open(detail.data!)}>Open source <ArrowUpRight size={15} /></button>
              <Link className="button secondary compact" to={'/workspace/chunking?document=' + selected}>Chunk in lab <ArrowUpRight size={15} /></Link></>}
              <button className="button secondary compact" onClick={() => process(selected).unwrap().then(() => toast.success('Reprocessing queued')).catch((e) => toast.error(errorText(e)))}
                disabled={['pending', 'processing'].includes(detail.data.status)}><RefreshCw size={14} />{detail.data.status === 'failed' ? 'Retry' : 'Reprocess'}</button>
              <Confirm title="Delete this document?" onConfirm={() => deleteDocument(selected).unwrap().then(() => {setSelected(''); toast.success('Document deleted')}).catch((e) => toast.error(errorText(e)))}
                trigger={<button className="icon-button danger-text" aria-label="Delete document"><Trash2 size={17} /></button>}>Its file, indexes, and derived evidence will be removed.</Confirm>
            </div>
          </div>
          {detail.data.extracted_text_preview && <details className="inline-details"><summary>Extracted text preview</summary><pre>{detail.data.extracted_text_preview}</pre></details>}
          {selectedIndexes.length > 0 && <div className="inspector-content border-top"><h3>Indexes</h3>{selectedIndexes.map((idx) => <div className="mini-index" key={idx.id}>
            <strong>{idx.strategy_id.replaceAll('_', ' ')}</strong><Status value={idx.status} /><small>{idx.embedding_model}</small>
            {idx.error_message && <small>{idx.error_message}</small>}
            <Confirm title="Delete this index?" trigger={<button className="icon-button" aria-label="Delete index"><Trash2 size={15} /></button>}
              onConfirm={() => deleteIndex(idx.id).unwrap().then(() => toast.success('Index deleted')).catch((e) => toast.error(errorText(e)))}>The source stays available for indexing.</Confirm>
          </div>)}</div>}
          {jobs.data?.filter((j) => j.document_id === selected && ['pending', 'running'].includes(j.status)).map((j) =>
            <div className="inspector-content border-top" key={j.id}><p>{j.progress?.message || 'Queued'}</p>
              <progress value={j.progress?.current ?? 0} max={j.progress?.total || 1} aria-label="Job progress" />
              {j.type !== 'evaluate' && <button className="button secondary compact" onClick={() => cancel(j.id).unwrap().catch((e) => toast.error(errorText(e)))}>Cancel job</button>}</div>)}
        </>}
      </aside>
    </div>
    {source && <SourceViewer key={source.id + source.page} source={source} close={() => setSource(undefined)} />}
  </div>
}
