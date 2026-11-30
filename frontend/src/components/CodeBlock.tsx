import { useEffect, useRef, type ReactNode } from 'react'
import hljs from 'highlight.js/lib/core'
import bash from 'highlight.js/lib/languages/bash'
import javascript from 'highlight.js/lib/languages/javascript'
import json from 'highlight.js/lib/languages/json'
import python from 'highlight.js/lib/languages/python'
import sql from 'highlight.js/lib/languages/sql'
import typescript from 'highlight.js/lib/languages/typescript'

for (const [name, language] of Object.entries({bash, javascript, json, python, sql, typescript})) {
  hljs.registerLanguage(name, language)
}

export function CodeBlock({children, className}: {children: ReactNode; className?: string}) {
  const ref = useRef<HTMLElement>(null)
  const text = String(children ?? '')
  useEffect(() => {
    const node = ref.current
    const language = className?.match(/^language-([\w-]+)$/)?.[1]
    if (node && language && hljs.getLanguage(language)) {
      node.textContent = text
      delete node.dataset.highlighted
      hljs.highlightElement(node)
    }
  }, [text, className])
  return <code ref={ref} className={className}>{text}</code>
}
