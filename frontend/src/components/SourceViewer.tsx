import * as Dialog from '@radix-ui/react-dialog'
import { ArrowLeft, ArrowRight, ArrowUpRight, FileText, X } from 'lucide-react'
import { useState } from 'react'
import { api, base } from '../store/api'
import { ErrorNotice, Loading } from './ui'

export type SourceLocation = {id: string; page: number; label?: string}
export function SourceViewer({source, close}: {source: SourceLocation; close: () => void}) {
  const [page, setPage] = useState(source.page)
  const [view, setView] = useState<'text' | 'pdf'>('text')
  const data = api.usePageQuery({id: source.id, page})
  const doc = api.useDocumentQuery(source.id)
  const count = doc.data?.page_count || 1
  const file = base + '/documents/' + source.id + '/file#page=' + page
  return <Dialog.Root open onOpenChange={(open) => {if (!open) close()}}><Dialog.Portal>
    <Dialog.Overlay className="overlay" /><Dialog.Content className="dialog source-dialog">
      <div className="dialog-header"><FileText size={20} /><Dialog.Title>{data.data?.filename || source.label || 'Source document'}</Dialog.Title>
        <Dialog.Close className="icon-button" aria-label="Close source"><X size={20} /></Dialog.Close></div>
      <Dialog.Description className="sr-only">Read the extracted source page or open the original PDF.</Dialog.Description>
      <div className="source-toolbar"><button className="icon-button" aria-label="Previous page" disabled={page <= 1} onClick={() => setPage(page - 1)}><ArrowLeft size={17} /></button>
        <span>Page {page} of {count}</span><button className="icon-button" aria-label="Next page" disabled={page >= count} onClick={() => setPage(page + 1)}><ArrowRight size={17} /></button>
        {data.data?.is_pdf && <><button className="button secondary compact" onClick={() => setView(view === 'text' ? 'pdf' : 'text')}>{view === 'text' ? 'View PDF' : 'Extracted text'}</button>
          <a href={file} target="_blank" rel="noreferrer" className="button secondary compact">Open PDF <ArrowUpRight size={15} /></a></>}
      </div>
      <ErrorNotice error={data.error} />{data.isFetching ? <Loading label="Opening source page" /> :
        view === 'pdf' && data.data?.is_pdf ? <div className="pdf-preview"><img alt={'Original PDF, page ' + page}
          src={base + '/documents/' + source.id + '/pages/' + page + '/image'} /></div> :
        <pre className="source-text">{data.data?.text}</pre>}
    </Dialog.Content>
  </Dialog.Portal></Dialog.Root>
}
