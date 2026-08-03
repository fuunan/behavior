import { expect, test } from '@playwright/test'
import { spawn, spawnSync, type ChildProcess } from 'node:child_process'
import { mkdtempSync, mkdirSync } from 'node:fs'
import { tmpdir } from 'node:os'
import path from 'node:path'
import { prepareDatabase } from './database'

let backend: ChildProcess
let runtimeDir: string
let videoDir: string

function windowsSqliteUrl(filePath: string) {
  return `sqlite+aiosqlite:///${filePath.replaceAll('\\', '/')}`
}

function createTestVideo(filePath: string) {
  const script = [
    'import cv2, numpy as np, sys',
    'writer=cv2.VideoWriter(sys.argv[1], cv2.VideoWriter_fourcc(*"MJPG"), 10, (640,480))',
    '[(lambda frame, i: (cv2.circle(frame, (320,240), 190, (40,40,40), 5), cv2.circle(frame, (390+i*2,240), 18, (15,15,15), -1), writer.write(frame)))(np.full((480,640,3), 220, dtype=np.uint8), i) for i in range(24)]',
    'writer.release()',
  ].join(';')
  const result = spawnSync(
    process.platform === 'win32' ? 'python' : 'python3',
    ['-c', script, filePath],
  )
  if (result.status !== 0) throw new Error(result.stderr.toString())
}

function createFixtureFiles() {
  runtimeDir = mkdtempSync(path.join(tmpdir(), 'behaviorapp-browser-e2e-'))
  videoDir = path.join(runtimeDir, '1het-m-1')
  mkdirSync(videoDir, { recursive: true })
  for (let trial = 1; trial <= 12; trial += 1) {
    const day = String(2 + Math.floor((trial - 1) / 3)).padStart(2, '0')
    const prefix = trial <= 3 ? '1het-m-1-' : ''
    createTestVideo(
      path.join(videoDir, `${prefix}trie${trial}_2026-07-${day}_12_00_00_0.avi`),
    )
  }
  createTestVideo(path.join(videoDir, 'test5d_2026-07-06_09_36_42_0.avi'))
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

test.beforeAll(async () => {
  createFixtureFiles()
  const projectRoot = path.resolve(process.cwd(), '..')
  const databaseUrl = windowsSqliteUrl(path.join(runtimeDir, 'browser-e2e.db'))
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

test('researcher completes the Barnes workflow without logging in', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByText('项目总览')).toBeVisible()
  await expect(page.getByText('本机运行 · 数据不上传')).toBeVisible()

  await page.getByRole('button', { name: '新建项目' }).click()
  await page.getByPlaceholder('项目名称').fill('Barnes 浏览器验收')
  await page.getByPlaceholder('描述（可选）').fill('Playwright 端到端测试')
  await page.locator('.ant-modal .ant-btn-primary').click()
  await expect(page.getByText('Barnes 浏览器验收')).toBeVisible()

  await page.getByText('Barnes 浏览器验收', { exact: true }).click()
  await expect(page.getByRole('heading', { name: '小鼠管理' })).toBeVisible()
  await page.getByRole('button', { name: '添加小鼠' }).click()
  const mouseDialog = page.getByRole('dialog', { name: '添加小鼠' })
  await mouseDialog.getByLabel('小鼠名称').fill('1het-m-1')
  await page.locator('.ant-modal:visible .ant-btn-primary').click()
  const mouseRow = page.getByRole('row').filter({ hasText: '1het-m-1' })
  await mouseRow.getByRole('button', { name: '实验数据与分析' }).click()
  await page.getByRole('button', { name: '新建实验记录' }).click()
  const experimentDialog = page.getByRole('dialog', { name: '新建实验记录' })
  await experimentDialog.getByLabel('实验名称').fill('Barnes 认知实验')
  await experimentDialog.locator('.ant-select').first().click()
  await page.locator('.ant-select-dropdown:visible .ant-select-item-option-content')
    .filter({ hasText: /^Barnes 迷宫$/ })
    .click()
  await page.locator('.ant-modal:visible .ant-btn-primary').click()

  const experimentRow = page.getByRole('row').filter({ hasText: 'Barnes 认知实验' })
  await experimentRow.getByRole('button', { name: '追踪分析' }).click()
  await expect(page.getByText('导入与整理实验视频')).toBeVisible()
  await page.getByPlaceholder(/例如/).fill(videoDir)
  await page.getByRole('button', { name: '读取文件夹' }).click()
  await expect(page.getByText('13', { exact: true }).first()).toBeVisible()
  await page.getByRole('button', { name: '确认并开始标定' }).click()

  await expect(page.getByText('逐鼠确认逃生洞')).toBeVisible()
  await expect(page.getByLabel('装置区域标定编辑器')).toBeVisible()
  await page.getByTitle('1 号洞', { exact: true }).click()
  await page.locator('.ant-select-dropdown:visible .ant-select-item-option-content')
    .filter({ hasText: /^7 号洞$/ })
    .click()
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
  await page.getByRole('button', { name: '保存当前小鼠标定' }).click()

  await expect(page.getByText('运行推荐分析方案')).toBeVisible()
  await page.getByRole('button', { name: '开始自动追踪与分析' }).click()

  await expect(page.getByText('轨迹预览与质量检查')).toBeVisible()
  const trajectoryImage = page.getByAltText(/快速视频预览/)
  await expect(trajectoryImage).toBeVisible()
  await expect.poll(() => trajectoryImage.evaluate(
    node => (node as HTMLImageElement).naturalWidth,
  )).toBeGreaterThan(0)
  await page.getByRole('button', { name: '查看结果' }).click()

  await expect(page.getByText('Barnes 分析结果')).toBeVisible()
  await expect(page.getByText('逃生潜伏期', { exact: true })).toBeVisible()
  await expect(page.getByText('当前分析版本')).toBeVisible()
  await expect(page.getByText(/运行时间 \d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}/).first()).toBeVisible()
  await expect(page.getByText(/v\d+ · 最新/).first()).toBeVisible()
  await expect.poll(() => page.getByAltText('Barnes 最终轨迹图').evaluate(
    node => (node as HTMLImageElement).naturalWidth,
  )).toBeGreaterThan(0)
  await expect.poll(() => page.getByAltText('Barnes 活动位置热度图').evaluate(
    node => (node as HTMLImageElement).naturalWidth,
  )).toBeGreaterThan(0)
})
