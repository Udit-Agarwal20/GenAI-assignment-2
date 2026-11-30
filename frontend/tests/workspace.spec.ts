import { expect, test } from '@playwright/test'
import AxeBuilder from '@axe-core/playwright'
import { mkdirSync } from 'node:fs'
import { resolve } from 'node:path'

const output = resolve(process.cwd(),'../output/playwright')
mkdirSync(output,{recursive:true})
const pages = [
  ['', 'Workspace overview'], ['assistant','AI Assistant'], ['library','Knowledge Base'], ['chunking','Chunking Lab'],
  ['vectors','Vector Explorer'], ['pipeline','Pipeline Inspector'], ['evaluation','Evaluation Studio'],
  ['history','Chat History'], ['settings','Settings'],
]

test('desktop, tablet, mobile, command palette and accessibility', async ({page}) => {
  const errors: string[] = []
  page.on('pageerror', (error) => errors.push(error.message))
  await page.goto('/')
  await expect(page.getByRole('heading',{name:'Every answer. Backed by evidence.'})).toBeVisible()
  await page.screenshot({path:resolve(output,'landing-desktop.png'),fullPage:true})
  await page.getByRole('link',{name:'Open workspace'}).first().click()
  await expect(page.getByRole('heading',{name:'Workspace overview'})).toBeVisible()
  const scan = await new AxeBuilder({page}).withTags(['wcag2a','wcag2aa','wcag21aa','wcag22aa']).analyze()
  expect(scan.violations.map((v) => ({id:v.id,nodes:v.nodes.map((n) => n.target)}))).toEqual([])
  for (const [slug,title] of pages) {
    await page.goto('/workspace' + (slug ? '/' + slug : ''))
    await expect(page.getByRole('heading',{name:title,exact:true})).toBeVisible()
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
    if (!slug) await expect(page.locator('.metric-card strong').first()).not.toHaveText('—')
    if (slug === 'pipeline') await expect(page.locator('.flow-label strong').first()).toBeVisible()
    await page.evaluate(() => document.fonts.ready)
    await page.screenshot({path:resolve(output,(slug || 'overview') + '-desktop.png')})
  }
  await page.keyboard.press('Control+k')
  await page.getByRole('textbox',{name:'Find a page'}).fill('chunk')
  await page.keyboard.press('Enter')
  await expect(page.getByRole('heading',{name:'Chunking Lab'})).toBeVisible()
  await page.setViewportSize({width:768,height:1024})
  await page.evaluate(() => {window.scrollTo(0, 0); (document.activeElement as HTMLElement)?.blur()})
  await page.screenshot({path:resolve(output,'chunking-tablet.png')})
  await page.setViewportSize({width:390,height:844})
  await page.getByRole('button',{name:'Open sidebar'}).click()
  await expect(page.getByRole('navigation',{name:'Workspace'})).toBeVisible()
  await page.getByRole('link',{name:'Settings',exact:true}).click()
  await page.getByRole('combobox',{name:'Theme',exact:true}).selectOption('light')
  await expect(page.locator('html')).toHaveAttribute('data-theme','light')
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
  await page.screenshot({path:resolve(output,'settings-mobile-ivory.png')})
  const retrievalCount = page.getByRole('spinbutton',{name:'Default retrieval count',exact:true})
  await retrievalCount.fill('16')
  await page.getByRole('button',{name:'Save retrieval defaults'}).click()
  await expect(page.getByText('Retrieval defaults saved')).toBeVisible()
  await page.reload()
  await expect(page.getByRole('spinbutton',{name:'Default retrieval count',exact:true})).toHaveValue('16')
  await page.goto('/')
  await expect(page.getByRole('heading',{name:'Every answer. Backed by evidence.'})).toBeVisible()
  await page.screenshot({path:resolve(output,'landing-mobile.png'),fullPage:true})
  expect(errors).toEqual([])
})

test('upload, compare, index, retrieve streamed evidence, and delete', async ({page,request}) => {
  const fileName = 'browser-policy-' + Date.now() + '.md'
  const policy = '# Browser access \n\nWarehouse badges expire after 24 months. Security renews badges.\n\n# Equipment\n\nGloves are issued every shift.'
  await page.goto('/workspace/library')
  const dataTransfer = await page.evaluateHandle(({filename,content}) => {
    const transfer = new DataTransfer()
    transfer.items.add(new File([content],filename,{type:'text/markdown'}))
    return transfer
  }, {filename:fileName,content:policy})
  await page.locator('.dropzone').dispatchEvent('drop',{dataTransfer})
  await dataTransfer.dispose()
  await expect(page.getByRole('heading',{name:fileName,exact:true})).toBeVisible()
  await page.getByLabel('Upload files',{exact:true}).setInputFiles({name:fileName,mimeType:'text/markdown',buffer:Buffer.from(policy)})
  await expect(page.getByRole('alert')).toContainText('already exists')
  await page.getByRole('link',{name:'Chunk in lab'}).click({timeout:15000})
  await expect(page.getByRole('combobox',{name:'Document',exact:true})).not.toHaveValue('')
  await page.getByRole('combobox',{name:'Compare another strategy'}).selectOption('fixed_size')
  await page.getByRole('spinbutton',{name:'Chunk Size (chars)',exact:true}).fill('600')
  await page.getByRole('button',{name:'Compare chunks'}).click()
  await expect(page.getByRole('heading',{name:'Section-Aware',exact:true})).toBeVisible()
  await expect(page.getByRole('heading',{name:'Fixed-Size Character',exact:true})).toBeVisible()
  await page.locator('.chunk-row summary').first().click()
  await page.getByRole('button',{name:'Highlight in source',exact:true}).first().click()
  await expect(page.getByRole('heading',{name:'Source boundary',exact:true})).toBeVisible()
  await page.locator('.source-highlight').getByRole('button',{name:'Close',exact:true}).click()
  await page.getByRole('button',{name:'Build index',exact:true}).click()
  await expect(page.getByText('Index build queued')).toBeVisible()
  await page.getByRole('button',{name:'Section-Aware',exact:true}).click()
  await page.getByRole('button',{name:'Build index',exact:true}).click()
  const getIndexes = async () => (await (await request.get('/api/v1/indexes')).json()) as {id:string;name:string;document_id:string;status:string;strategy_id:string}[]
  await expect.poll(async () => (await getIndexes()).filter((i) => i.name.startsWith(fileName) && i.status === 'ready').length,{timeout:45_000}).toBe(2)
  const scope = (await getIndexes()).find((i) => i.name.startsWith(fileName) && i.strategy_id === 'section_aware')!
  await page.goto('/workspace/assistant?index=' + scope.id)
  await expect(page.getByRole('combobox',{name:'Primary index'})).toHaveValue(scope.id)
  await page.getByRole('textbox',{name:'Question',exact:true}).fill('When do warehouse badges expire?')
  await page.getByRole('button',{name:'Send question'}).click()
  await expect(page.getByText('Generation is disabled. Retrieved evidence is available below.')).toBeVisible({timeout:40_000})
  await page.locator('.evidence-card summary').first().click()
  await page.getByRole('button',{name:'Open source',exact:true}).first().click()
  await expect(page.getByRole('dialog')).toContainText('Page 1 of 1')
  await expect(page.getByRole('dialog')).toContainText('24 months')
  await page.screenshot({path:resolve(output,'assistant-evidence.png')})
  await page.getByRole('button',{name:'Close source'}).click()
  await page.getByRole('link',{name:'Inspect pipeline'}).click()
  await expect(page.locator('.inspector')).toContainText('hybrid')
  await page.goto('/workspace/library')
  await page.getByRole('button',{name:new RegExp(fileName)}).click()
  await page.getByRole('button',{name:'Delete document'}).click()
  await page.getByRole('button',{name:'Delete',exact:true}).click()
  await expect(page.getByText('Document deleted')).toBeVisible()
  expect((await request.get('/api/v1/indexes/' + scope.id)).status()).toBe(404)
  expect((await request.get('/api/v1/documents/' + scope.document_id + '/file')).status()).toBe(404)
})

function twoPagePdf(marker: string) {
  const first = 'BT /F1 14 Tf 40 700 Td (Access policy ' + marker + ') Tj ET'
  const second = 'BT /F1 14 Tf 18 TL 40 700 Td (2. Badge expiry) Tj T* (Badges expire after 24 months.) Tj ET'
  const elements = [
    '<< /Type /Catalog /Pages 2 0 R >>',
    '<< /Type /Pages /Kids [3 0 R 4 0 R] /Count 2 >>',
    '<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 7 0 R >> >> /Contents 5 0 R >>',
    '<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 7 0 R >> >> /Contents 6 0 R >>',
    '<< /Length ' + first.length + ' >>\nstream\n' + first + '\nendstream',
    '<< /Length ' + second.length + ' >>\nstream\n' + second + '\nendstream',
    '<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',
  ]
  let pdf = '%PDF-1.4\n'
  const offsets = [0]
  for (const [i, object] of elements.entries()) {
    offsets.push(pdf.length)
    pdf += (i + 1) + ' 0 obj\n' + object + '\nendobj\n'
  }
  const xref = pdf.length
  pdf += 'xref\n0 ' + offsets.length + '\n0000000000 65535 f \n'
  pdf += offsets.slice(1).map((offset) => String(offset).padStart(10,'0') + ' 00000 n \n').join('')
  pdf += 'trailer\n<< /Size ' + offsets.length + ' /Root 1 0 R >>\nstartxref\n' + xref + '\n%%EOF\n'
  return Buffer.from(pdf,'ascii')
}

test('renders the original PDF on its specified page and navigates back', async ({page}) => {
  const marker = String(Date.now())
  const filename = 'page-test-' + marker + '.pdf'
  await page.goto('/workspace/library')
  await page.getByLabel('Upload files',{exact:true}).setInputFiles({
    name:filename,mimeType:'application/pdf',buffer:twoPagePdf(marker),
  })
  await page.getByRole('button',{name:'Open source',exact:true}).click({timeout:15_000})
  await expect(page.getByRole('dialog')).toContainText('Page 1 of 2')
  await page.getByRole('button',{name:'Next page'}).click()
  await expect(page.getByRole('dialog')).toContainText('Badges expire after 24 months.')
  await page.getByRole('button',{name:'View PDF'}).click()
  const image = page.getByRole('img',{name:'Original PDF, page 2'})
  await expect.poll(() => image.evaluate((element: HTMLImageElement) => element.naturalWidth)).toBeGreaterThan(300)
  await page.screenshot({path:resolve(output,'pdf-page-two.png')})
  await page.getByRole('button',{name:'Previous page'}).click()
  await expect(page.getByRole('img',{name:'Original PDF, page 1'})).toBeVisible()
  await page.getByRole('button',{name:'Close source'}).click()
  await page.getByRole('button',{name:'Delete document'}).click()
  await page.getByRole('button',{name:'Delete',exact:true}).click()
  await expect(page.getByText('Document deleted')).toBeVisible()
})

test('chat directly with an uploaded PDF and switch its chunking method', async ({page, request}) => {
  test.setTimeout(160_000)
  const marker = String(Date.now())
  const name = 'direct-pdf-chat-' + marker + '.pdf'
  const pdf = twoPagePdf(marker)
  const settings = await (await request.get('/api/v1/settings')).json()
  let id: string | undefined
  let conversation: string | null = null
  try {
    await page.goto('/workspace/assistant')
    const method = page.getByRole('combobox',{name:'Chunking method',exact:true})
    await method.selectOption('section_aware')
    const file = page.getByLabel('Choose PDF to upload',{exact:true})
    await file.setInputFiles({name,mimeType:'application/pdf',buffer:pdf})
    const primary = page.getByRole('combobox',{name:'Primary index',exact:true})
    await expect(primary.locator('option:checked')).toHaveText(name + ' · Section-Aware',{timeout:45_000})
    id = await page.getByRole('combobox',{name:'PDF document',exact:true}).inputValue()
    expect(id).toBeTruthy()

    await page.getByRole('textbox',{name:'Question',exact:true}).fill('After how many months do badges expire?')
    await page.getByRole('button',{name:'Send question'}).click()
    if (settings.generation_enabled) {
      await expect(page.locator('.message.assistant')).toContainText('24 months',{timeout:110_000})
      await page.getByRole('button',{name:new RegExp('E[0-9]+ · ' + name)}).first().click()
      await expect(page.getByRole('dialog')).toContainText('Page 2 of 2')
      await expect(page.getByRole('dialog')).toContainText('Badges expire after 24 months.')
      await page.getByRole('button',{name:'Close source'}).click()
    } else {
      await expect(page.locator('.message.assistant')).toContainText('Retrieved evidence is available below.',{timeout:30_000})
    }
    await expect(page).toHaveURL(/conversation=/)
    conversation = new URL(page.url()).searchParams.get('conversation')

    await method.selectOption('fixed_size')
    await page.getByRole('button',{name:'Use this method',exact:true}).click()
    await expect(primary.locator('option:checked')).toHaveText(name + ' · Fixed-Size Character',{timeout:35_000})
    await expect(page.getByRole('heading',{name:'New conversation',exact:true})).toBeVisible()
    await file.setInputFiles({name,mimeType:'application/pdf',buffer:pdf})
    await expect(page.getByRole('button',{name:'Upload PDF',exact:true})).toBeEnabled()
    await expect(primary.locator('option:checked')).toHaveText(name + ' · Fixed-Size Character')
    const indexes = await (await request.get('/api/v1/indexes')).json()
    expect(indexes.filter((item: {document_id: string; status: string}) => item.document_id === id && item.status === 'ready')).toHaveLength(2)
  } finally {
    if (id) await request.delete('/api/v1/documents/' + id)
    if (conversation) await request.delete('/api/v1/conversations/' + conversation)
  }
})
