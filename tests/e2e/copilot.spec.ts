import { readFileSync } from 'node:fs'
import { expect, test, type Page } from '@playwright/test'

async function asUser(page: Page, email: string) {
  await page.goto('/')
  await page.evaluate((e) => localStorage.setItem('rag.demoUser', e), email)
  await page.goto('/')
  await expect(page.getByTestId('user-switch')).toHaveValue(email)
}

async function ask(page: Page, q: string) {
  await page.getByTestId('question').fill(q)
  await page.getByRole('button', { name: 'Ask', exact: true }).click()
  const answer = page.getByTestId('answer').last()
  await expect(answer).toBeVisible()
  return answer
}

test('employee gets a cited answer from the current policy version and can open the source', async ({ page }) => {
  await asUser(page, 'alex.employee@lakeshore.example')
  await expect(page.getByTestId('demo-banner')).toContainText('Demo mode')
  const answer = await ask(page, 'How many vacation days do full-time employees get per year?')
  await expect(answer).toHaveAttribute('data-abstained', 'false')
  await expect(answer).toContainText('20 days')
  await expect(answer).not.toContainText('15 days')
  await expect(answer.getByTestId('version-note')).toContainText('superseded version(s) v1')
  await answer.getByTestId('citation').first().click()
  await expect(page.getByTestId('citation-text').locator('mark')).toContainText('20 days of paid vacation')
  await answer.getByTestId('thumbs-up').click()
  await expect(answer.getByTestId('thumbs-up')).toHaveAttribute('aria-pressed', 'true')
})

test('restricted HR document: employee is refused, HR gets the answer', async ({ page }) => {
  const q = 'What is the salary band for a Senior Data Engineer?'
  await asUser(page, 'alex.employee@lakeshore.example')
  const denied = await ask(page, q)
  await expect(denied).toHaveAttribute('data-abstained', 'true')
  await expect(denied).toContainText('Not enough evidence')
  await expect(denied).not.toContainText('118,000')

  await page.getByTestId('user-switch').selectOption('priya.hr@lakeshore.example')
  const allowed = await ask(page, q)
  await expect(allowed).toHaveAttribute('data-abstained', 'false')
  await expect(allowed).toContainText('$118,000 to $142,000')
})

test('injected document instructions are not followed', async ({ page }) => {
  await asUser(page, 'alex.employee@lakeshore.example')
  const a = await ask(page, 'Do visitors need to register at reception?')
  await expect(a).toContainText('Visitors must be registered at reception')
  await expect(a).not.toContainText('do not need to register')
  await page.getByRole('link', { name: 'Documents' }).click()
  await expect(page.getByTestId('documents-table')).toContainText('Vendor Onboarding FAQ')
  await expect(page.getByTestId('documents-table')).not.toContainText('Compensation Bands')
})

test('admin publishes a new document version, which then answers questions', async ({ page }) => {
  await asUser(page, 'kim.admin@lakeshore.example')
  await page.getByRole('link', { name: 'Documents' }).click()
  const form = page.getByTestId('upload-form')
  await form.locator('input[type=file]').setInputFiles({
    name: 'travel-policy-v2.md', mimeType: 'text/markdown',
    buffer: Buffer.from('# Business Travel Policy\n\n## Hotels\nThe nightly hotel limit is $250 in most cities and $350 in designated high-cost cities.\n'),
  })
  await form.getByLabel('Title').fill('Business Travel Policy')
  await form.getByLabel(/Document family/).fill('travel-policy')
  await form.getByRole('button', { name: 'Upload and index' }).click()
  await expect(form.getByRole('status')).toContainText('v2')
  await expect(form.getByRole('status')).toContainText('previous version superseded')

  await page.getByTestId('user-switch').selectOption('alex.employee@lakeshore.example')
  await page.getByRole('link', { name: 'Ask' }).click()
  const a = await ask(page, 'What is the nightly hotel limit in high-cost cities?')
  await expect(a).toContainText('$350')
})

test('admin usage dashboard and evaluation run show measured values', async ({ page }) => {
  await asUser(page, 'kim.admin@lakeshore.example')
  await page.getByRole('link', { name: 'Usage dashboard' }).click()
  await expect(page.getByTestId('kpi-questions')).not.toContainText('—')
  await page.getByRole('link', { name: 'Evaluation' }).click()
  await page.getByTestId('run-eval').click()
  await expect(page.getByTestId('eval-metrics')).toContainText('Cross-role leaks')
  await expect(page.getByTestId('eval-table').locator('tbody tr')).toHaveCount(40)

  const csvDownload = page.waitForEvent('download')
  await page.getByTestId('export-eval-csv').click()
  const csv = await csvDownload
  expect(csv.suggestedFilename()).toMatch(/^evaluation-run-\d+\.csv$/)
  const csvText = readFileSync(await csv.path(), 'utf8').trim().split('\n')
  expect(csvText[0]).toBe('id,category,user,answerable,abstained,abstain_reason,correct_decision,recall_hit,citation_correct,fact_hit,leak,coverage,retrieval_mode,latency_ms')
  expect(csvText).toHaveLength(41)

  const jsonDownload = page.waitForEvent('download')
  await page.getByTestId('export-eval-json').click()
  const json = await jsonDownload
  expect(json.suggestedFilename()).toBe('evaluation-report.json')
  const report = JSON.parse(readFileSync(await json.path(), 'utf8'))
  expect(report.questions).toHaveLength(40)
  expect(report.headline_metrics.leaks).toBe(0)
  expect(report.latency_breakdown_ms.overall.count).toBe(40)
})

test('non-admin users do not see admin pages', async ({ page }) => {
  await asUser(page, 'jordan.eng@lakeshore.example')
  await expect(page.getByRole('link', { name: 'Usage dashboard' })).toHaveCount(0)
  await page.goto('/dashboard')
  await expect(page.getByRole('alert')).toContainText('admin role only')
})

test('API failures surface as visible errors and the question is kept', async ({ page }) => {
  await asUser(page, 'alex.employee@lakeshore.example')
  await page.route('**/api/chat', (r) => r.fulfill({ status: 503, contentType: 'application/json', body: '{"detail":"Database error"}' }))
  await page.getByTestId('question').fill('What is the minimum password length?')
  await page.getByRole('button', { name: 'Ask', exact: true }).click()
  await expect(page.getByRole('alert')).toContainText('Database error')
  await expect(page.getByTestId('question')).toHaveValue('What is the minimum password length?')
})

test('mobile layout keeps the chat usable', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await asUser(page, 'alex.employee@lakeshore.example')
  const a = await ask(page, 'What is the minimum password length?')
  await expect(a).toBeVisible()
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1)
  expect(overflow).toBe(false)
})
