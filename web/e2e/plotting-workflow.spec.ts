import { expect, test } from '@playwright/test'
import { spawn, type ChildProcess } from 'node:child_process'
import { mkdtempSync } from 'node:fs'
import { tmpdir } from 'node:os'
import path from 'node:path'
import { prepareDatabase } from './database'

let backend: ChildProcess
let runtimeDir: string
let experimentId: number

function windowsSqliteUrl(filePath: string) {
  return `sqlite+aiosqlite:///${filePath.replaceAll('\\', '/')}`
}

async function waitForServer() {
  const deadline = Date.now() + 30_000
  while (Date.now() < deadline) {
    try {
      const response = await fetch('http://127.0.0.1:18765/health')
      if (response.ok) return
    } catch {
      // The process is still starting.
    }
    await new Promise(resolve => setTimeout(resolve, 200))
  }
  throw new Error('MouseTrack browser E2E server did not start')
}

async function api(pathname: string, init?: RequestInit) {
  const response = await fetch(`http://127.0.0.1:18765/api/v1${pathname}`, {
    headers: { 'content-type': 'application/json', ...(init?.headers || {}) },
    ...init,
  })
  if (!response.ok) {
    throw new Error(`${pathname}: ${response.status} ${await response.text()}`)
  }
  return response.json()
}

async function seedCompletedExperiment() {
  const project = await api('/projects', {
    method: 'POST',
    body: JSON.stringify({ name: '绘图浏览器验收' }),
  })
  const mice = []
  for (let index = 1; index <= 12; index += 1) {
    mice.push(await api(`/mice?project_id=${project.id}`, {
      method: 'POST',
      body: JSON.stringify({
        mouse_id: `FIG-${index}`,
        genotype: index <= 2 ? 'WT' : 'KO',
        sex: index % 2 ? 'M' : 'F',
      }),
    }))
  }
  const experiment = await api(`/experiments?project_id=${project.id}`, {
    method: 'POST',
    body: JSON.stringify({
      name: '旷场绘图实验',
      paradigm: 'OF',
      mouse_ids: mice.map(mouse => mouse.id),
    }),
  })
  experimentId = experiment.id
  const paradigms = await api('/workflows/paradigms')
  const calibration = paradigms.find((item: any) => item.code === 'OF').default_calibration
  await api(`/workflows/experiments/${experimentId}/calibrations/experiment`, {
    method: 'PUT',
    body: JSON.stringify({ config: calibration }),
  })
  for (let index = 0; index < mice.length; index += 1) {
    const analysis = await api(`/workflows/experiments/${experimentId}/analyze`, {
      method: 'POST',
      body: JSON.stringify({
        subject_label: mice[index].mouse_id,
        mouse_id: mice[index].id,
        tracking_data: Array.from({ length: 180 }, (_, frame) => ({
          X: 150 + (frame * (4 + index)) % 680,
          Y: 150 + (frame * (6 + index)) % 680,
        })),
      }),
    })
    const workflow = await api(`/workflows/experiments/${experimentId}`)
    const pendingReviews = workflow.review_events.filter(
      (item: any) => item.analysis_id === analysis.id && item.status === 'pending',
    )
    for (const review of pendingReviews) {
      await api(`/workflows/experiments/${experimentId}/reviews/${review.id}`, {
        method: 'POST',
        body: JSON.stringify({
          action: 'confirm',
          note: 'Browser E2E trajectory review passed',
        }),
      })
    }
  }
}

test.beforeAll(async () => {
  runtimeDir = mkdtempSync(path.join(tmpdir(), 'behaviorapp-plot-e2e-'))
  const projectRoot = path.resolve(process.cwd(), '..')
  const databaseUrl = windowsSqliteUrl(path.join(runtimeDir, 'plotting-e2e.db'))
  prepareDatabase(projectRoot, databaseUrl)
  backend = spawn(
    process.platform === 'win32' ? 'python' : 'python3',
    ['-m', 'uvicorn', 'backend.app.main:app', '--host', '127.0.0.1', '--port', '18765', '--log-level', 'warning'],
    {
      cwd: projectRoot,
      env: {
        ...process.env,
        DATABASE_URL: databaseUrl,
        FILE_STORAGE_ROOT: path.join(runtimeDir, 'files'),
        RAW_LIBRARY_ROOT: path.join(runtimeDir, 'raw'),
        STANDALONE_MODE: 'true',
        DEBUG: 'false',
        COMPUTE_BACKEND: 'cpu_opencv',
        GPU_WORKER_ENABLED: 'false',
        ML_RUNTIME: 'disabled',
      },
      stdio: 'ignore',
    },
  )
  await waitForServer()
  await seedCompletedExperiment()
})

test.afterAll(() => {
  backend?.kill()
})

test('researcher creates, edits and exports a figure from analysis results', async ({ page }) => {
  await page.goto('/')

  await page.getByRole('menuitem', { name: '批量分析' }).click()
  await page.getByRole('combobox', { name: '批量分析目标项目' }).click()
  await page.locator('.ant-select-dropdown:visible .ant-select-item-option-content')
    .filter({ hasText: '绘图浏览器验收' })
    .click()
  await expect(page.getByText('批量标定与分析方案')).toBeVisible()
  await page.getByRole('switch', { name: '重新分析已有结果' }).click()
  await expect(page.getByRole('button', { name: /一键应用至所选 12 条记录/ })).toBeEnabled()
  await page.getByRole('button', { name: /一键应用至所选 12 条记录/ }).click()
  await expect(page.getByText('本批配置已应用')).toBeVisible()
  const download = page.waitForEvent('download')
  await page.getByRole('button', { name: '导出宽表结果' }).click()
  expect((await download).suggestedFilename()).toContain('mousetrack-OF-wide.csv')

  await page.getByRole('menuitem', { name: '统计分析与绘图' }).click()
  await page.getByRole('combobox', { name: '统计实验类型' }).click()
  await page.locator('.ant-select-dropdown:visible .ant-select-item-option-content')
    .filter({ hasText: 'OF' })
    .click()
  await page.getByRole('combobox', { name: '目标项目' }).click()
  await page.locator('.ant-select-dropdown:visible .ant-select-item-option-content')
    .filter({ hasText: '绘图浏览器验收' })
    .click()
  await expect(page.getByText('已选择 12 / 12 只统计就绪小鼠')).toBeVisible()
  await expect(page.getByRole('row', { name: /^FIG-1\s/ })).toBeVisible()
  await page.getByRole('button', { name: '清空选择' }).click()
  await expect(page.getByText('已选择 0 / 12 只统计就绪小鼠')).toBeVisible()
  await page.getByRole('checkbox', { name: '跨页全选筛选结果' }).check()
  await expect(page.getByText('已选择 12 / 12 只统计就绪小鼠')).toBeVisible()
  const candidateTable = page.locator('.ant-table-wrapper').filter({
    has: page.getByRole('row', { name: /^FIG-1\s/ }),
  })
  await candidateTable.locator('.ant-pagination-next:not(.ant-pagination-disabled)').click()
  const laterPageRow = page.getByRole('row', { name: /^FIG-8\s/ })
  await expect(laterPageRow).toBeVisible()
  await expect(laterPageRow.getByRole('checkbox')).toBeChecked()
  await page.getByRole('combobox', { name: '按性别筛选' }).click()
  await page.locator('.ant-select-dropdown:visible .ant-select-item-option-content')
    .filter({ hasText: '雄性' })
    .click()
  await page.getByRole('button', { name: '仅选择筛选结果' }).click()
  await expect(page.getByText('已选择 6 / 12 只统计就绪小鼠')).toBeVisible()
  await page.getByRole('button', { name: '选择全部可用小鼠' }).click()
  await expect(page.getByText('已选择 12 / 12 只统计就绪小鼠')).toBeVisible()
  await page.getByRole('button', { name: '创建统计数据集' }).click()

  await expect(page.getByText('科研绘图工作区')).toBeVisible()
  await page.getByRole('button', { name: '生成推荐图' }).click()

  await expect(page.getByText('已渲染')).toBeVisible()
  await expect(page.getByRole('img', { name: /behavioral outcomes/ })).toBeVisible()
  await expect(page.getByText('multi_panel', { exact: false }).first()).toBeVisible()
  await expect(page.getByText('发表图基础检查通过')).toBeVisible()
  await expect(page.getByRole('link', { name: '数据 CSV' })).toBeVisible()
  await expect(page.getByRole('link', { name: '绘图配方' })).toBeVisible()
  await expect(page.getByRole('link', { name: '统计报告' })).toBeVisible()
  const figureDownload = page.waitForEvent('download')
  await page.getByRole('link', { name: /下载 (PNG|SVG|PDF|TIFF)/ }).click()
  expect((await figureDownload).suggestedFilename()).toMatch(
    /^mousetrack-OF\.(png|svg|pdf|tiff)$/,
  )

  await page.reload()
  await expect(page.getByRole('img', { name: /behavioral outcomes/ })).toBeVisible()
  await expect(page.getByRole('link', { name: '数据 CSV' })).toBeVisible()

  const image = page.getByRole('img', { name: /behavioral outcomes/ })
  const previousSource = await image.getAttribute('src')
  const updateResponse = page.waitForResponse(response =>
    response.request().method() === 'PATCH'
    && /\/api\/v1\/plotting\/projects\/\d+$/.test(response.url()),
  )
  const renderResponse = page.waitForResponse(response =>
    response.request().method() === 'POST'
    && /\/api\/v1\/plotting\/projects\/\d+\/render$/.test(response.url()),
  )
  await page.getByRole('combobox', { name: '绘图类型' })
    .locator('xpath=ancestor::div[contains(@class,"ant-select")]')
    .first()
    .click()
  await page.locator('.ant-select-dropdown:visible .ant-select-item-option-content')
    .filter({ hasText: /^柱状图/ })
    .click()
  const updated = await updateResponse
  expect(updated.ok(), await updated.text()).toBeTruthy()
  expect((await renderResponse).ok()).toBeTruthy()
  await expect.poll(() => image.getAttribute('src')).not.toBe(previousSource)
  await expect(image).toBeVisible()

  await page.getByRole('button', { name: '返回数据集列表' }).click()
  await expect(page.getByText('科研绘图', { exact: true })).toBeVisible()
  const datasetRow = page.getByRole('row').filter({ hasText: 'OF · 12 只小鼠' })
  await datasetRow.getByRole('button', { name: '删除' }).click()
  await page.locator('.ant-popconfirm .ant-btn-primary').click()
  await expect(datasetRow).toHaveCount(0)
  await expect(page.getByText('还没有统计绘图数据集')).toBeVisible()
})
