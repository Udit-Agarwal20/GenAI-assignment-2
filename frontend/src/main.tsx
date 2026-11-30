import { lazy, Suspense, useEffect } from 'react'
import { createRoot } from 'react-dom/client'
import { Provider } from 'react-redux'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { Toaster } from 'sonner'
import { store, useAppSelector } from './store/store'
import { Loading } from './components/ui'
import Workspace from './components/Workspace'
import '@fontsource-variable/space-grotesk/wght.css'
import '@fontsource-variable/inter/wght.css'
import '@fontsource-variable/jetbrains-mono/wght.css'
import './styles/app.css'

const Landing = lazy(() => import('./pages/Landing'))
const Overview = lazy(() => import('./pages/Overview'))
const Assistant = lazy(() => import('./pages/Assistant'))
const Library = lazy(() => import('./pages/Library'))
const Chunking = lazy(() => import('./pages/Chunking'))
const Vectors = lazy(() => import('./pages/Vectors'))
const Pipeline = lazy(() => import('./pages/Pipeline'))
const Evaluation = lazy(() => import('./pages/Evaluation'))
const History = lazy(() => import('./pages/History'))
const Settings = lazy(() => import('./pages/Settings'))

function App() {
  const {theme, collapsed} = useAppSelector((state) => state.shell)
  useEffect(() => {document.documentElement.dataset.theme = theme; localStorage.setItem('axiom-theme', theme)}, [theme])
  useEffect(() => localStorage.setItem('axiom-sidebar', collapsed ? 'collapsed' : 'wide'), [collapsed])
  return <BrowserRouter><Suspense fallback={<Loading />}><Routes>
    <Route path="/" element={<Landing />} />
    <Route path="/workspace" element={<Workspace />}>
      <Route index element={<Overview />} />
      <Route path="assistant" element={<Assistant />} /><Route path="library" element={<Library />} />
      <Route path="chunking" element={<Chunking />} /><Route path="vectors" element={<Vectors />} />
      <Route path="pipeline" element={<Pipeline />} /><Route path="evaluation" element={<Evaluation />} />
      <Route path="history" element={<History />} /><Route path="settings" element={<Settings />} />
    </Route>
    <Route path="*" element={<Navigate to="/" replace />} />
  </Routes></Suspense><Toaster theme={theme} position="bottom-right" closeButton /></BrowserRouter>
}

createRoot(document.getElementById('root')!).render(<Provider store={store}><App /></Provider>)
