import { useDeferredValue, useState } from 'react'
import { ArrowUpRight, Download, History as HistoryIcon, Pencil, Search, Trash2 } from 'lucide-react'
import { Link } from 'react-router-dom'
import { toast } from 'sonner'
import { api } from '../store/api'
import { Confirm, download, Empty, ErrorNotice, Heading, Loading, errorText, prettyDate } from '../components/ui'

export default function History() {
  const [load] = api.useLazyConversationQuery()
  const [del] = api.useDeleteConversationMutation()
  const [rename] = api.useRenameMutation()
  const [search, setSearch] = useState('')
  const conversations = api.useConversationsQuery(useDeferredValue(search.trim()))
  const [editing, setEditing] = useState('')
  const [title, setTitle] = useState('')
  const records = conversations.currentData ?? []
  return <div className="page"><Heading kicker="CONVERSATIONS" title="Chat History">Find, rename, or export your past conversations.</Heading>
    <section className="panel"><div className="panel-head"><h2><HistoryIcon size={18} /> Conversations</h2></div>
      <div className="filters"><label className="search-input"><Search size={16} /><input aria-label="Search conversations" placeholder="Search titles and messages" maxLength={180} value={search} onChange={(e) => setSearch(e.target.value)} /></label></div>
      <ErrorNotice error={conversations.error} />{conversations.isLoading ? <Loading /> : !records.length ?
        <Empty title={search ? 'No matches found' : 'No conversations yet'} target="/workspace/assistant" label="Open AI Assistant">Start a conversation with an indexed source.</Empty> : records.map((c) =>
        <div className="list-row history-row" key={c.id}>
          {editing === c.id ? <form className="actions start" onSubmit={(e) => {e.preventDefault(); if (title.trim()) void rename({id:c.id,title:title.trim()}).unwrap().then(() => setEditing('')).catch((err) => toast.error(errorText(err)))}}>
            <input aria-label="Conversation title" autoFocus value={title} onChange={(e) => setTitle(e.target.value)} maxLength={120} required /><button className="button primary compact">Save</button>
            <button className="button secondary compact" type="button" onClick={() => setEditing('')}>Cancel</button></form> :
            <Link className="history-title" to={'/workspace/assistant?conversation=' + c.id}><strong>{c.title}</strong><small>{prettyDate(c.updated_at)}</small></Link>}
          <div className="actions"><Link className="icon-button" to={'/workspace/assistant?conversation=' + c.id} aria-label="Open conversation"><ArrowUpRight size={17} /></Link>
            <button className="icon-button" aria-label="Rename conversation" onClick={() => {setEditing(c.id);setTitle(c.title)}}><Pencil size={16} /></button>
            <button className="icon-button" aria-label="Export conversation" onClick={() => load(c.id).unwrap().then((value) => download('axiom-conversation-' + c.id + '.json', JSON.stringify(value,null,2))).catch((e) => toast.error(errorText(e)))}><Download size={16} /></button>
            <Confirm title="Delete this conversation?" trigger={<button className="icon-button danger-text" aria-label="Delete conversation"><Trash2 size={16} /></button>}
              onConfirm={() => del(c.id).unwrap().then(() => toast.success('Conversation deleted')).catch((e) => toast.error(errorText(e)))}>This removes the conversation and its stored answers.</Confirm></div>
        </div>)}</section>
  </div>
}
