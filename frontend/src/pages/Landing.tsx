import { Component, lazy, Suspense, useEffect, useState, type ReactNode } from 'react'
import { ArrowDown, ArrowRight, ArrowUpRight, AudioLines, BookOpen, Boxes, Check, ChevronRight,
  FileText, FlaskConical, GitBranch, Layers3, ScanLine, Waypoints } from 'lucide-react'
import { Link } from 'react-router-dom'
import { Logo } from '../components/ui'
import { api } from '../store/api'
import type { Preview } from '../store/types'
import '../styles/landing.css'

const WebGLScene = lazy(() => import('../components/Constellation'))
const sample = '# Policy 4.2 — Equipment access\n\nWarehouse staff may borrow shared equipment after completing safety orientation. A supervisor must approve access to powered equipment.\n\n## Exception\n\nVisitors may enter designated areas with an escort. Visitors may never operate powered equipment.'
const steps = [
  {label:'Extract', icon:FileText, description:'Keep document text tied to its original page and section.'},
  {label:'Chunk', icon:Layers3, description:'Choose how evidence is segmented and how much context carries across boundaries.'},
  {label:'Embed', icon:Waypoints, description:'Represent indexed passages as vectors and keep a parallel lexical search path.'},
  {label:'Retrieve', icon:ScanLine, description:'Find candidate passages and rank them within the selected indexes.'},
  {label:'Cite', icon:Check, description:'Validate source identifiers and open the exact page behind a citation.'},
]
class VisualBoundary extends Component<{children: ReactNode}, {failed: boolean}> {
  state = {failed: false}
  static getDerivedStateFromError() {return {failed: true}}
  render() {return this.state.failed ? null : this.props.children}
}
const constellation = Array.from({length:85}, (_, i) => {
  const z = 1 - 2 * (i + .5) / 85
  const radius = Math.sqrt(1 - z * z)
  const angle = i * 2.39996323
  return {x:220 + 152 * radius * Math.cos(angle), y:220 + 152 * radius * Math.sin(angle), z}
})
const links = constellation.flatMap((start, i) => constellation.slice(i+1).flatMap((end,j) =>
  Math.hypot(start.x-end.x,start.y-end.y,(start.z-end.z)*150) < 66 ? [{start,end,id:i+'-'+j}] : []))

function StaticConstellation() {
  return <svg className="static-constellation" viewBox="0 0 440 440" focusable="false">
    <g stroke="#99c7a0">{links.map(({start,end,id}) =>
      <line key={id} x1={start.x} y1={start.y} x2={end.x} y2={end.y} opacity={(start.z + end.z + 2) * .085 + .03} />)}</g>
    {constellation.map(({x,y,z},i) => <circle key={i} cx={x} cy={y} r={i % 13 === 0 ? 3.6 : 1.8}
      fill={i % 3 === 0 ? '#c8f69b' : '#9ac0ac'} opacity={.35 + .29 * (z + 1)} />)}
    <path d="M220 180 258 233 220 260 182 233 220 180Zm0 0v80m-38-27 38-13 38 13" fill="none" stroke="#c8f69b" opacity=".62" />
  </svg>
}

function Orb() {
  const [enabled, setEnabled] = useState(false)
  useEffect(() => {
    if (!matchMedia('(prefers-reduced-motion: reduce)').matches) {
      const el = document.createElement('canvas')
      const context = el.getContext('webgl2')
      if (context) {
        context.getExtension('WEBGL_lose_context')?.loseContext()
        setEnabled(true)
      }
    }
  }, [])
  return <div className="orb-visual" aria-hidden="true">
    <div className="orb-atmosphere" /><div className="orbit orbit-a" /><div className="orbit orbit-b" />
    <div className="orb-ring" /><div className="orb-core" />
    <StaticConstellation />
    {enabled && <div className="canvas-wrap"><VisualBoundary><Suspense><WebGLScene /></Suspense></VisualBoundary></div>}
    <div className="orb-cross first">+</div><div className="orb-cross second">+</div>
    <span className="orb-caption"><span /> KNOWLEDGE CONSTELLATION</span>
  </div>
}

export default function Landing() {
  const [step, setStep] = useState(1)
  const [strategy, setStrategy] = useState('section_aware')
  const [sampleResult, setSampleResult] = useState<Preview>()
  const [preview, previewState] = api.usePreviewMutation()
  useEffect(() => {
    let current = true
    preview({strategy_id: strategy, params: strategy === 'fixed_size' ? {chunk_size: 120, overlap: 0} : {}, text: sample})
      .unwrap().then((next) => {if (current) setSampleResult(next)}).catch(() => {if (current) setSampleResult(undefined)})
    return () => {current = false}
  }, [strategy, preview])
  return <div className="landing">
    <a className="skip-link" href="#landing-main">Skip to content</a>
    <header className="site-header"><div className="site-width site-nav">
      <Link to="/" aria-label="AXIOM home"><Logo /></Link>
      <nav aria-label="Main navigation"><a href="#pipeline">Pipeline</a><a href="#laboratory">Laboratory</a><a href="#evidence">Evidence</a></nav>
      <Link className="button secondary nav-cta" to="/workspace">Open workspace <ArrowUpRight size={16} /></Link>
    </div></header>
    <main id="landing-main">
      <section className="hero site-width">
        <div className="hero-copy">
          <div className="hero-label"><span className="hero-label-dot" /> DOCUMENT INTELLIGENCE WORKSPACE</div>
          <h1>Every answer.<br />Backed by <em>evidence.</em></h1>
          <p>Ask questions across your documents, experiment with how they’re indexed, and inspect the sources behind each answer.</p>
          <div className="hero-actions"><Link className="button primary large" to="/workspace">Open workspace <ArrowRight size={18} /></Link>
            <a className="button hero-secondary large" href="#pipeline">Explore the pipeline <ArrowDown size={16} /></a></div>
        </div>
        <Orb />
      </section>
      <div className="hero-divider"><div className="site-width"><span>FROM SOURCE TO CITATION</span><span>EXTRACT <ChevronRight /> CHUNK <ChevronRight /> EMBED <ChevronRight /> RETRIEVE <ChevronRight /> CITE</span></div></div>
      <section className="site-width landing-section" id="pipeline">
        <div className="landing-section-header"><p className="eyebrow">PIPELINE</p><h2>Follow the evidence.</h2><p>Inspect each step that turns document content into a cited answer.</p></div>
        <div className="landing-steps" aria-label="Pipeline stages">{steps.map(({label, icon: Icon}, i) =>
          <button type="button" key={label} className={i === step ? 'selected' : ''} onClick={() => setStep(i)} aria-pressed={i === step}><Icon size={22} />{label}</button>)}</div>
        <div className="step-detail"><GitBranch size={22} /><p><strong>{steps[step].label}</strong> {steps[step].description}</p></div>
      </section>
      <section className="site-width landing-section landing-split" id="laboratory">
        <div className="landing-section-header"><p className="eyebrow">CHUNKING LAB</p><h2>Change the boundaries.</h2><p>Compare how different strategies split the same passage. Use the lab to tune parameters and build separate indexes.</p>
          <Link to="/workspace/chunking" className="button secondary">Open the lab <ArrowUpRight size={16} /></Link></div>
        <div className="sample-card"><div className="sample-head"><Layers3 size={18} />Sample document
          <select aria-label="Sample chunking strategy" value={strategy} onChange={(e) => setStrategy(e.target.value)}>
            <option value="section_aware">Section-aware</option><option value="fixed_size">Fixed-size</option><option value="sentence_based">Sentence-based</option>
          </select></div>
          {previewState.isLoading ? <p className="sample-text">Calculating boundaries…</p> :
          sampleResult ? <div className="sample-results">{sampleResult.chunks.map((c) => <div className="sample-chunk" key={c.chunk_id}>{c.original_text}</div>)}</div>
            : <p className="sample-text">{sample}</p>}
        </div>
      </section>
      <section className="site-width landing-section landing-split evidence-demo" id="evidence">
        <div className="sample-card"><div className="sample-head"><BookOpen size={18} />Illustrative answer</div>
          <p className="demo-question">Can visitors operate powered equipment?</p>
          <p className="sample-text">Visitors may enter designated areas with an escort. The policy prohibits visitors from operating powered equipment. <a href="#demo-source" className="cite">E1</a></p>
          <div id="demo-source" className="demo-source"><FileText size={16} /><div><strong>Equipment access · Exception</strong><p>“Visitors may never operate powered equipment.”</p></div></div>
        </div>
        <div className="landing-section-header"><p className="eyebrow">SOURCE VERIFICATION</p><h2>Open the source.</h2><p>Read the retrieved passage and jump to its page before you act on an answer.</p></div>
      </section>
      <section className="site-width landing-section feature-cards">
        {[[BookOpen, 'Knowledge Base', 'Upload PDFs, text, Markdown, and Word documents.'], [FlaskConical, 'Chunking Lab', 'Compare ten strategies and inspect exact boundaries.'],
          [Boxes, 'Vector Explorer', 'Explore projections of the embeddings in your indexes.'], [AudioLines, 'Evaluation Studio', 'Run source-span benchmarks across comparable indexes.']].map(([Glyph, title, description]) => {
            const Icon = Glyph as typeof BookOpen
            return <article key={String(title)}><Icon size={24} /><h3>{String(title)}</h3><p>{String(description)}</p></article>
          })}
      </section>
    </main>
    <footer className="site-width site-footer"><Link to="/" aria-label="AXIOM home"><Logo /></Link><span>Every answer. Backed by evidence.</span><Link to="/workspace">Open workspace <ArrowUpRight size={15} /></Link></footer>
  </div>
}
