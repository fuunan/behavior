import { expect, test } from '@playwright/test'
import { spawn, spawnSync, type ChildProcess } from 'node:child_process'
import { mkdtempSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import path from 'node:path'
import { prepareDatabase } from './database'

let backend: ChildProcess
let runtimeDir: string
let videoPath: string
let trackingCsv: string

function windowsSqliteUrl(filePath: string) {
  return `sqlite+aiosqlite:///${filePath.replaceAll('\\', '/')}`
}

function createTestVideo(filePath: string) {
  const script = [
    'import cv2, numpy as np, sys',
    'writer=cv2.VideoWriter(sys.argv[1], cv2.VideoWriter_fourcc(*"MJPG"), 10, (640,480))',
    'frame=np.full((480,640,3), 220, dtype=np.uint8)',
    'cv2.rectangle(frame, (70,50), (570,430), (40,40,40), 5)',
    // Keep the source video duration aligned with the 180-row tracking CSV so
    // the local re-tracking acceptance step exercises real source frames.
    '[writer.write(cv2.circle(frame.copy(), (120+i%300,240), 18, (10,10,10), -1)) for i in range(180)]',
    'writer.release()',
  ].join(';')
  const result = spawnSync(
    process.platform === 'win32' ? 'python' : 'python3',
    ['-c', script, filePath],
  )
  if (result.status !== 0) throw new Error(result.stderr.toString())
}

async function waitForServer() {
  const deadline = Date.now() + 30_000
  while (Date.now() < deadline) {
    try {
      const response = await fetch('http://127.0.0.1:18765/health')
      if (response.ok) return
    } catch {
      // 后端仍在启动。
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

async function seedAssignedWorkflow(experimentName: string) {
  const projects = await api('/projects')
  const project = projects.find((item: any) => item.name === '五范式统一工作台验收')
  if (!project) throw new Error('Unified E2E project was not found')
  const records = await api(`/experiments/records?project_id=${project.id}`)
  const record = records.find((item: any) => item.experiment_name === experimentName)
  if (!record) throw new Error(`Unified E2E record was not found: ${experimentName}`)

  // Seed through the current preprocessing contract: the compatibility
  // workflow-import API does not create preprocess outputs or formal slot
  // assignments, so it is intentionally insufficient for readiness checks.
  const recordings = await api('/preprocessing/recordings/register', {
    method: 'POST',
    body: JSON.stringify({ project_id: project.id, paths: [videoPath] }),
  })
  const recipe = await api('/preprocessing/recipes', {
    method: 'POST',
    body: JSON.stringify({
      project_id: project.id,
      name: `unified-${record.experiment_id}-passthrough`,
      materialize: false,
      operations: [{ type: 'passthrough' }],
    }),
  })
  const run = await api('/preprocessing/runs', {
    method: 'POST',
    body: JSON.stringify({ recording_id: recordings[0].id, recipe_id: recipe.id }),
  })
  const definitions = await api('/workflows/paradigms')
  const definition = definitions.find((item: any) => item.code === record.paradigm)
  const slotKey = definition?.input_contract?.slots?.[0]?.key
  if (!slotKey) throw new Error(`No input slot found for ${record.paradigm}`)
  await api('/preprocessing/assignments', {
    method: 'POST',
    body: JSON.stringify({
      output_id: run.outputs[0].id,
      experiment_id: record.experiment_id,
      mouse_id: record.mouse_db_id,
      role: 'focal',
      slot_key: slotKey,
    }),
  })
}

test.beforeAll(async () => {
  runtimeDir = mkdtempSync(path.join(tmpdir(), 'behaviorapp-five-workflows-'))
  videoPath = path.join(runtimeDir, 'mouse-01_trial1_2026-07-25.avi')
  createTestVideo(videoPath)
  trackingCsv = path.join(runtimeDir, 'tracking.csv')
  const rows = ['X,Y']
  for (let index = 0; index < 180; index += 1) {
    rows.push(`${150 + (index * 6) % 700},${150 + (index * 9) % 700}`)
  }
  writeFileSync(trackingCsv, rows.join('\n'))

  const projectRoot = path.resolve(process.cwd(), '..')
  const databaseUrl = windowsSqliteUrl(path.join(runtimeDir, 'five-workflows.db'))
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
})

test.afterAll(() => {
  backend?.kill()
})

test('OF, NOR, EPM and 3CT use the same complete researcher workflow', async ({ page }) => {
  const cases = [
    { code: 'OF', label: '旷场 (OF)', name: '统一旷场验收', result: '旷场分析结果' },
    { code: 'NOR', label: '新物体识别 (NOR)', name: '统一新物体验收', result: '新物体识别分析结果' },
    { code: 'EPM', label: '十字高架 (EPM)', name: '统一十字高架验收', result: '十字高架分析结果' },
    { code: '3CT', label: '三箱社交 (3CT)', name: '统一三箱验收', result: '三箱社交分析结果' },
  ]

  await page.goto('/')
  await page.getByRole('button', { name: '新建项目' }).click()
  await page.getByPlaceholder('项目名称').fill('五范式统一工作台验收')
  await page.locator('.ant-modal .ant-btn-primary').click()
  await page.getByText('五范式统一工作台验收', { exact: true }).click()
  await page.getByRole('button', { name: '添加小鼠' }).click()
  const mouseDialog = page.getByRole('dialog', { name: '添加小鼠' })
  await mouseDialog.getByLabel('小鼠名称').fill('UNIFIED-M01')
  await mouseDialog.locator('.ant-btn-primary').click()
  await expect(mouseDialog).not.toBeVisible()
  const mouseRow = page.getByRole('row').filter({ hasText: 'UNIFIED-M01' })
  await mouseRow.getByRole('button', { name: '实验数据与分析' }).click()

  for (const item of cases) {
    await page.getByRole('button', { name: '新建实验记录' }).click()
    const experimentDialog = page.getByRole('dialog', { name: '新建实验记录' })
    await experimentDialog.getByLabel('实验名称').fill(item.name)
    await experimentDialog.locator('.ant-select').first().click()
    await page.locator('.ant-select-dropdown:visible .ant-select-item-option-content')
      .filter({ hasText: item.label })
      .click()
    await page.locator('.ant-modal:visible .ant-btn-primary').click()
    await expect(page.getByRole('cell', { name: item.name, exact: true })).toBeVisible()
  }

  for (const item of cases) {
    if (!(await page.getByRole('cell', { name: item.name, exact: true }).isVisible())) {
      await page.getByRole('row').filter({ hasText: 'UNIFIED-M01' })
        .getByRole('button', { name: '实验数据与分析' }).click()
    }
    const mouseArchive = page.getByRole('dialog').filter({ hasText: '实验数据库' })
    await mouseArchive.locator('.ant-select').first().click()
    await page.locator('.ant-select-dropdown:visible .ant-select-item-option-content')
      .filter({ hasText: item.code })
      .click()
    const row = page.getByRole('row').filter({ hasText: item.name })
    await seedAssignedWorkflow(item.name)
    await row.getByRole('button', { name: '追踪分析' }).click()
    await expect(page.getByText('实验数据处理 · 本机运行 · 数据不上传')).toBeVisible()
    await expect(page.getByText(item.code, { exact: true }).first()).toBeVisible()

    await expect(page.getByText(/装置标定/).first()).toBeVisible()
    const calibrationEditor = page.getByLabel('装置区域标定编辑器')
    await expect(calibrationEditor).toBeVisible()
    await page.getByRole('button', { name: '下一步：设置标尺' }).click()
    const calibrationBox = await page.locator('rect[aria-label="比例标尺绘制层"]').boundingBox()
    if (!calibrationBox) throw new Error('Calibration editor is not visible')
    await page.mouse.move(
      calibrationBox.x + calibrationBox.width * 0.3,
      calibrationBox.y + calibrationBox.height * 0.5,
    )
    await page.mouse.down()
    await page.mouse.move(
      calibrationBox.x + calibrationBox.width * 0.7,
      calibrationBox.y + calibrationBox.height * 0.5,
      { steps: 8 },
    )
    await page.mouse.up()
    await page.getByRole('button', { name: '保存标定并继续' }).click()

    await expect(page.getByText('运行推荐分析方案')).toBeVisible()
    if (item.code === 'OF') {
      await page.getByRole('button', { name: '开始自动追踪并分析' }).click()
      await expect(page.getByText('分析已转入后台；切换小鼠或页面不会终止任务')).toBeVisible()
      await page.goBack()
      await expect(page.getByRole('heading', { name: '小鼠管理' })).toBeVisible()
      await page.goForward()
      await expect(page.getByText('轨迹预览与质量检查')).toBeVisible({ timeout: 30_000 })
    } else {
      await page.getByText('导入外部追踪结果', { exact: true }).click()
      const csvInputs = page.locator('input[type="file"][accept*=".csv"]')
      const expectedInputs = item.code === '3CT' ? 3 : item.code === 'NOR' ? 2 : 1
      await expect(csvInputs).toHaveCount(expectedInputs)
      for (let index = 0; index < expectedInputs; index += 1) {
        await csvInputs.nth(index).setInputFiles(trackingCsv)
      }
      await page.getByRole('button', { name: '使用追踪结果开始分析' }).click()
    }

    await expect(page.getByText('轨迹预览与质量检查')).toBeVisible()
    const trajectoryImage = page.getByAltText(/快速视频预览/)
    await expect.poll(() => trajectoryImage.evaluate(
      node => (node as HTMLImageElement).naturalWidth,
    )).toBeGreaterThan(0)
    if (item.code === '3CT') {
      await expect(page.getByText('轨迹检查与校正')).toBeVisible()
      await page.getByRole('button', { name: '放置重追踪锚点' }).click()
      const correctionStage = page.locator('.trajectory-review-stage')
      await correctionStage.click({ position: { x: 320, y: 200 } })
      await expect(page.getByText(/锚点 \d{2}:\d{2}/)).toBeVisible()
      await page.getByRole('button', { name: '从锚点局部重追踪' }).click()
      await expect(page.getByText('局部重追踪完成，并生成新的分析版本')).toBeVisible()
      await expect(page.getByText('轨迹检查与校正')).toBeVisible()
    }
    await page.getByRole('button', { name: '查看分析结果' }).click()
    const resultHeading = page.getByText(item.result)
    await expect(resultHeading).toBeVisible()
    await expect(page.getByText(/运行时间 \d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}/).first()).toBeVisible()
    await expect(page.getByText(/v\d+ · 最新/).first()).toBeVisible()
    await expect(page.getByText('当前分析版本')).toBeVisible()
    await expect.poll(() => page.getByAltText('最终分析轨迹图').evaluate(
      node => (node as HTMLImageElement).naturalWidth,
    )).toBeGreaterThan(0)
    await expect.poll(() => page.getByAltText('活动位置热度图').evaluate(
      node => (node as HTMLImageElement).naturalWidth,
    )).toBeGreaterThan(0)
    if (item.code === '3CT') {
      await expect(page.getByText('社交侧与指标重新计算')).toBeVisible()
      await page.getByText('右侧为社交侧', { exact: true }).click()
      await page.getByRole('button', { name: '复用轨迹并生成新结果版本' }).click()
      await expect(page.getByText(/v2 · 最新/).first()).toBeVisible()
      await expect(page.getByText('右侧', { exact: true }).first()).toBeVisible()
      const versionSelect = page.getByRole('combobox', { name: '查看分析版本' })
      await versionSelect.locator('xpath=ancestor::div[contains(@class, "ant-select")]').first().click()
      await versionSelect.press('ArrowDown')
      await versionSelect.press('Enter')
      await expect(page.getByText('历史分析版本', { exact: true })).toBeVisible()
      await expect.poll(() => page.getByAltText('最终分析轨迹图').evaluate(
        node => (node as HTMLImageElement).naturalWidth,
      )).toBeGreaterThan(0)
    }
    await page.goBack()
    await expect(page.getByRole('heading', { name: '小鼠管理' })).toBeVisible()
  }

  await page.getByRole('menuitem', { name: '批量分析' }).click()
  await page.getByRole('combobox', { name: '批量分析目标项目' }).click()
  await page.locator('.ant-select-dropdown:visible .ant-select-item-option-content')
    .filter({ hasText: '五范式统一工作台验收' })
    .click()
  await page.locator('.ant-select', {
    has: page.getByRole('combobox', { name: '批量分析实验类型' }),
  }).click()
  await page.locator('.ant-select-dropdown:visible .ant-select-item-option-content')
    .filter({ hasText: 'OF' })
    .click()
  await page.getByRole('switch', { name: '重新分析已有结果' }).click()
  await expect(page.getByRole('button', {
    name: /启动后台处理 1 只小鼠 · 1 条记录/,
  })).toBeEnabled()
  const directWorkflowRequests: string[] = []
  page.on('request', request => {
    if (/\/workflows\/experiments\/\d+\/analyze$/.test(request.url())) {
      directWorkflowRequests.push(request.url())
    }
  })
  const backgroundStart = page.waitForResponse(
    response => /\/analysis-batches\/\d+\/start$/.test(response.url())
      && response.request().method() === 'POST',
  )
  await page.getByRole('button', { name: /启动后台处理 1 只小鼠 · 1 条记录/ }).click()
  expect((await backgroundStart).ok()).toBeTruthy()
  await expect(page.getByText('批量任务已转入后台；离开页面不会终止分析')).toBeVisible()
  await expect(page.getByText(/分析完成/).first()).toBeVisible({
    timeout: 30_000,
  })
  expect(directWorkflowRequests).toEqual([])
})
