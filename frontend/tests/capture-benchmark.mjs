/** Capture measured workspace state after running scripts/benchmark.py. */
import { mkdir } from 'node:fs/promises'
import { resolve } from 'node:path'
import { chromium } from 'playwright'

const output = resolve('output/playwright')
await mkdir(output, {recursive:true})
const browser = await chromium.launch({channel:'chrome',args:['--enable-webgl','--use-angle=swiftshader','--enable-unsafe-swiftshader']})
try {
  const page = await browser.newPage({viewport:{width:1440,height:1000},baseURL:'http://127.0.0.1:5173'})
  const errors = []
  page.on('pageerror', (error) => errors.push(error.message))
  const capture = (filename) => page.screenshot({path:resolve(output,filename),animations:'disabled'})
  await page.goto('/')
  await page.locator('.orb-visual canvas').waitFor({timeout:20000})
  await capture('landing-webgl.png')
  await page.goto('/workspace/evaluation')
  await page.getByRole('combobox',{name:'Saved run',exact:true}).selectOption({label:'Rulebook · ten-strategy retrieval'})
  await page.getByRole('rowheader',{name:/sliding window/i}).waitFor()
  await capture('evaluation-results.png')
  await page.goto('/workspace/vectors')
  await page.getByRole('button',{name:'Inspect chunk 1',exact:true}).focus()
  await page.keyboard.press('Enter')
  await page.getByRole('heading',{name:'rulebook.pdf',exact:true}).waitFor()
  await capture('vector-real-2d.png')
  await page.getByRole('button',{name:'3D',exact:true}).click()
  await page.locator('.projection-3d canvas').waitFor()
  await capture('vector-real-3d.png')
  await page.goto('/workspace/chunking')
  await page.getByRole('combobox',{name:'Document',exact:true}).selectOption({label:'rulebook.pdf'})
  await page.getByRole('combobox',{name:'Compare another strategy'}).selectOption('fixed_size')
  await page.getByRole('button',{name:'Compare chunks'}).click()
  await page.getByRole('heading',{name:'Fixed-Size Character',exact:true}).waitFor()
  await capture('chunking-comparison.png')
  await page.goto('/workspace/pipeline')
  await page.getByText(/ms total/).waitFor()
  await capture('pipeline-trace.png')
  if (errors.length) throw new Error(errors.join('\n'))
  console.log('Captured real benchmark, chunk comparison, 2D and 3D embeddings, and WebGL landing.')
} finally {
  await browser.close()
}
