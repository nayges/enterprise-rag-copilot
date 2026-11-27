import { expect, test, type Page } from '@playwright/test'

// Captures README screenshots from the running app. Run with: npm run screenshots
test.skip(!process.env.CAPTURE_SCREENSHOTS, 'set CAPTURE_SCREENSHOTS=1')
const OUT = '../../screenshots'

async function asUser(page: Page, email: string) {
  await page.goto('/')
  await page.evaluate((e) => localStorage.setItem('rag.demoUser', e), email)
  await page.goto('/')
}
async function ask(page: Page, q: string) {
  await page.getByTestId('question').fill(q)
  await page.getByRole('button', { name: 'Ask', exact: true }).click()
  await expect(page.getByTestId('answer').last()).toBeVisible()
}

test('capture', async ({ page }) => {
  await asUser(page, 'alex.employee@lakeshore.example')
  await page.screenshot({ path: `${OUT}/01-ask-empty.png` })
  await ask(page, 'How many vacation days do full-time employees get per year?')
  await page.getByTestId('citation').first().click()
  await expect(page.getByTestId('citation-text')).toBeVisible()
  await page.screenshot({ path: `${OUT}/02-cited-answer-source-viewer.png` })
  await ask(page, 'What is the salary band for a Senior Data Engineer?')
  await page.screenshot({ path: `${OUT}/03-abstention-cross-role.png` })
  await page.getByTestId('user-switch').selectOption('priya.hr@lakeshore.example')
  await ask(page, 'What is the salary band for a Senior Data Engineer?')
  await page.screenshot({ path: `${OUT}/04-hr-allowed-answer.png` })
  for (const q of ['What is the dress code for the Paris office?', 'How long is paid parental leave for primary caregivers?']) await ask(page, q)
  await page.getByTestId('thumbs-up').last().click()

  await asUser(page, 'kim.admin@lakeshore.example')
  await page.getByRole('link', { name: 'Documents' }).click()
  await page.getByTestId('documents-table').getByText('Vendor Onboarding FAQ').click()
  await expect(page.getByTestId('doc-detail')).toContainText('flagged')
  await page.screenshot({ path: `${OUT}/05-documents-acl-versions-flags.png`, fullPage: true })
  await page.getByRole('link', { name: 'Usage dashboard' }).click()
  await expect(page.getByTestId('kpi-questions')).toBeVisible()
  await page.waitForTimeout(800)
  await page.screenshot({ path: `${OUT}/06-usage-dashboard.png`, fullPage: true })
  await page.getByRole('link', { name: 'Evaluation' }).click()
  await page.getByTestId('run-eval').click()
  await expect(page.getByTestId('eval-table')).toBeVisible()
  await page.screenshot({ path: `${OUT}/07-evaluation.png`, fullPage: true })
  await page.getByRole('link', { name: 'How it works' }).click()
  await page.screenshot({ path: `${OUT}/08-how-it-works.png` })
  await page.setViewportSize({ width: 390, height: 844 })
  await asUser(page, 'alex.employee@lakeshore.example')
  await ask(page, 'What is the daily meal allowance during business travel?')
  await page.screenshot({ path: `${OUT}/09-mobile.png`, fullPage: true })
})
