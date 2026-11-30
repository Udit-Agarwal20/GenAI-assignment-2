import { useEffect, useState } from 'react'
import { Activity, ArrowLeft, ArrowUpRight, BookOpen, Boxes, ChartNoAxesCombined, Command, FlaskConical, History,
  LayoutDashboard, Menu, MessageSquare, Moon, PanelLeftClose, Search, Settings, Sun, X } from 'lucide-react'
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import * as Dialog from '@radix-ui/react-dialog'
import { api } from '../store/api'
import { setTheme, toggleSidebar, useAppDispatch, useAppSelector } from '../store/store'
import { Logo } from './ui'

export const navigation = [
  {path: '', label: 'Overview', icon: LayoutDashboard},
  {path: 'assistant', label: 'AI Assistant', icon: MessageSquare},
  {path: 'library', label: 'Knowledge Base', icon: BookOpen},
  {path: 'chunking', label: 'Chunking Lab', icon: FlaskConical},
  {path: 'vectors', label: 'Vector Explorer', icon: Boxes},
  {path: 'pipeline', label: 'Pipeline Inspector', icon: Activity},
  {path: 'evaluation', label: 'Evaluation Studio', icon: ChartNoAxesCombined},
  {path: 'history', label: 'Chat History', icon: History},
  {path: 'settings', label: 'Settings', icon: Settings},
]
export const workspacePath = (path: string) => path ? '/workspace/' + path : '/workspace'

export default function Workspace() {
  const {collapsed, theme} = useAppSelector((state) => state.shell)
  const dispatch = useAppDispatch()
  const [mobile, setMobile] = useState(false)
  const [palette, setPalette] = useState(false)
  const [query, setQuery] = useState('')
  const location = useLocation()
  const navigate = useNavigate()
  const settings = api.useSettingsQuery()
  const {data: jobs} = api.useJobsQuery(undefined, {pollingInterval: 1800})
  const active = jobs?.filter((j) => ['pending', 'running'].includes(j.status)).length ?? 0

  useEffect(() => {
    const method = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault()
        setPalette((open) => !open)
      }
      if (event.key === 'Escape') setMobile(false)
    }
    window.addEventListener('keydown', method)
    return () => window.removeEventListener('keydown', method)
  }, [])
  useEffect(() => { setMobile(false) }, [location.pathname])
  const current = navigation.find((n) => workspacePath(n.path) === location.pathname)?.label || 'Workspace'
  const matches = navigation.filter((n) => n.label.toLowerCase().includes(query.toLowerCase()))
  function select(path: string) {
    navigate(workspacePath(path))
    setPalette(false)
    setQuery('')
  }

  return <div className={'workspace ' + (collapsed ? 'is-collapsed ' : '') + (mobile ? 'mobile-open' : '')}>
    <a className="skip-link" href="#main-content">Skip to content</a>
    {mobile && <button className="mobile-overlay" aria-label="Dismiss sidebar" onClick={() => setMobile(false)} />}
    <aside className="sidebar" aria-label="Workspace sidebar">
      <div className="side-brand"><Link to="/" aria-label="AXIOM home"><Logo small={collapsed} /></Link>
        <button className="icon-button collapse" title="Toggle sidebar" aria-label="Toggle sidebar" onClick={() => dispatch(toggleSidebar())}><PanelLeftClose size={17} /></button>
        <button className="icon-button mobile-close" aria-label="Close sidebar" onClick={() => setMobile(false)}><X size={19} /></button>
      </div>
      <div className="side-label">WORKSPACE</div>
      <nav aria-label="Workspace">
        {navigation.map(({path, label, icon: Icon}, index) => <NavLink key={path}
          className={({isActive}) => 'side-link ' + (isActive ? 'active ' : '') + ([3, 7].includes(index) ? 'group-start' : '')}
          to={workspacePath(path)} end title={label} aria-label={label}><Icon size={18} strokeWidth={1.6} /><span>{label}</span></NavLink>)}
      </nav>
      <div className="side-footer"><Link to="/" className="side-link" title="Back to AXIOM"><ArrowLeft size={16} /><span>Back to home</span></Link>
        <div className="side-environment"><span className={'live-dot ' + (settings.isError ? 'offline' : '')} />
          <span>{settings.isError ? 'API unavailable' : 'Local workspace'}</span></div>
      </div>
    </aside>
    <div className="workspace-body">
      <div className="command-bar">
        <div className="breadcrumbs"><button className="icon-button mobile-menu" aria-label="Open sidebar" onClick={() => setMobile(true)}><Menu size={22} /></button>
          <span>Workspace</span><span className="slash">/</span><strong>{current}</strong></div>
        <div className="command-actions">
          {active > 0 && <Link className="command-status" to="/workspace/library"><span className="live-dot" />{active} active</Link>}
          <Dialog.Root open={palette} onOpenChange={(open) => {setPalette(open); if (!open) setQuery('')}}>
            <Dialog.Trigger className="command-trigger" aria-label="Quick navigation"><Search size={16} /><span>Quick navigation</span><kbd><Command size={12} /> K</kbd></Dialog.Trigger>
            <Dialog.Portal><Dialog.Overlay className="overlay" /><Dialog.Content className="dialog palette">
              <Dialog.Title className="sr-only">Quick navigation</Dialog.Title>
              <Dialog.Description className="sr-only">Find a workspace page, then press Enter.</Dialog.Description>
              <div className="palette-input"><Search size={19} /><input autoFocus placeholder="Go to a page…" aria-label="Find a page" value={query}
                onChange={(e) => setQuery(e.target.value)} onKeyDown={(e) => {if (e.key === 'Enter' && matches[0]) select(matches[0].path)}} /></div>
              <div className="palette-matches">{matches.map(({path, label, icon: Icon}) => <button className="palette-row" key={path} onClick={() => select(path)}>
                <Icon size={18} />{label}<ArrowUpRight size={15} /></button>)}{!matches.length && <p>No matching pages.</p>}</div>
            </Dialog.Content></Dialog.Portal>
          </Dialog.Root>
          <button className="icon-button" title="Change theme" aria-label={theme === 'dark' ? 'Use light theme' : 'Use dark theme'}
            onClick={() => dispatch(setTheme(theme === 'dark' ? 'light' : 'dark'))}>{theme === 'dark' ? <Sun size={18} /> : <Moon size={18} />}</button>
        </div>
      </div>
      <main id="main-content" className="work-main"><Outlet /></main>
    </div>
  </div>
}
