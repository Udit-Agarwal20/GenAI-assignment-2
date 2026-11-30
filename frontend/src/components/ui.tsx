import type { ReactNode } from 'react'
import { AlertCircle, ArrowUpRight, FileText, LoaderCircle } from 'lucide-react'
import { Link } from 'react-router-dom'
import * as Dialog from '@radix-ui/react-dialog'

export function Logo({small = false}: {small?: boolean}) {
  return <span className="brand"><img src="/axiom.svg" alt="" width="34" height="34" />{!small && <span>AXIOM</span>}</span>
}
export function Heading({kicker, title, children, action}: {kicker: string; title: string; children?: ReactNode; action?: ReactNode}) {
  return <header className="page-heading">
    <div><p className="eyebrow">{kicker}</p><h1>{title}</h1>{children && <p className="subtitle">{children}</p>}</div>
    {action}
  </header>
}
export function Empty({title, children, target, label}: {title: string; children?: ReactNode; target?: string; label?: string}) {
  return <div className="empty"><span className="empty-icon"><FileText size={22} /></span><h3>{title}</h3>
    {children && <p>{children}</p>}{target && <Link className="button secondary" to={target}>{label}<ArrowUpRight size={15} /></Link>}
  </div>
}
export function errorText(error: unknown): string {
  if (error instanceof Error) return error.message
  if (typeof error === 'object' && error && 'data' in error && typeof error.data === 'object' &&
      error.data && 'detail' in error.data) {
    const detail = error.data.detail
    if (typeof detail === 'string') return detail
    if (detail && typeof detail === 'object' && 'message' in detail && typeof detail.message === 'string') return detail.message
    if (Array.isArray(detail)) return detail.map((e: {msg?: string}) => e.msg).filter(Boolean).join(' · ')
  }
  return 'The workspace request failed. Check that the API is running, then retry.'
}
export function ErrorNotice({error}: {error: unknown}) {
  return error ? <div className="notice danger" role="alert"><AlertCircle size={17} />{errorText(error)}</div> : null
}
export function Loading({label = 'Loading workspace'}: {label?: string}) {
  return <div className="loading" role="status"><LoaderCircle size={18} />{label}</div>
}
export function Status({value}: {value: string}) {
  return <span className={'status ' + value}><i aria-hidden="true" />{value.replaceAll('_', ' ')}</span>
}
export function formatBytes(value: number | null | undefined) {
  if (value == null) return '—'
  if (value < 1024) return value + ' B'
  return value < 1024 ** 2 ? (value / 1024).toFixed(1) + ' KB' : (value / 1024 ** 2).toFixed(1) + ' MB'
}
export function download(name: string, content: string, type = 'application/json') {
  const url = URL.createObjectURL(new Blob([content], {type}))
  const a = document.createElement('a')
  a.href = url
  a.download = name
  a.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
export function toCsv(rows: unknown[][]) {
  return rows.map((row) => row.map((v) => {
    const text = String(v ?? '')
    const safe = /^[\s]*[=+@-]/.test(text) && typeof v !== 'number' ? "'" + text : text
    return '"' + safe.replaceAll('"', '""') + '"'
  }).join(',')).join('\r\n')
}
export function Confirm({title, children, onConfirm, trigger}: {title: string; children: ReactNode; onConfirm: () => void; trigger: ReactNode}) {
  return <Dialog.Root><Dialog.Trigger asChild>{trigger}</Dialog.Trigger><Dialog.Portal>
    <Dialog.Overlay className="overlay" /><Dialog.Content className="dialog">
      <Dialog.Title>{title}</Dialog.Title><Dialog.Description>{children}</Dialog.Description>
      <div className="actions"><Dialog.Close className="button secondary">Cancel</Dialog.Close>
        <Dialog.Close className="button destructive" onClick={onConfirm}>Delete</Dialog.Close></div>
    </Dialog.Content>
  </Dialog.Portal></Dialog.Root>
}
export function prettyDate(input: string) {
  const value = input.endsWith('Z') || /[+-]\d{2}:\d{2}$/.test(input) ? input : input + 'Z'
  return new Intl.DateTimeFormat(undefined, {month: 'short', day: 'numeric', year: 'numeric'}).format(new Date(value))
}
