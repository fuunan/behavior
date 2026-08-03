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
    '[writer.write(frame) for _ in range(5)]',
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

test.beforeAll(async () => {
  runtimeDir = mkdtempSync(path.join(tmpdir(), 'behaviorapp-mouse-loop-'))
  videoPath = path.join(runtimeDir, 'E2E-M01_trial1_2026-07-25.avi')
  createTestVideo(videoPath)
  trackingCsv = path.join(runtimeDir, 'tracking.csv')
  const lines = ['X,Y']
  for (let index = 0; index < 180; index += 1) {
    lines.push(`${150 + (index * 5) % 700},${150 + (index * 7) % 700}`)
  }
  writeFileSync(trackingCsv, lines.join('\n'))

  const projectRoot = path.resolve(process.cwd(), '..')
  const databaseUrl = windowsSqliteUrl(path.join(runtimeDir, 'mouse-loop.db'))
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

test('researcher manages a mouse and receives a mouse-linked analysis result', async ({ page }) => {
  page.setDefaultTimeout(20_000)
  await page.goto('/')
  await page.getByRole('button', { name: '新建项目' }).click()
  await page.getByPlaceholder('项目名称').fill('小鼠实验闭环验收')
  await page.locator('.ant-modal .ant-btn-primary').click()
  await page.getByText('小鼠实验闭环验收', { exact: true }).click()

  await expect(page.getByRole('heading', { name: '小鼠管理' })).toBeVisible()
  await page.getByRole('button', { name: '添加小鼠' }).click()
  const mouseModal = page.getByRole('dialog', { name: '添加小鼠' })
  await mouseModal.getByLabel('小鼠名称').fill('E2E-M01')
  await mouseModal.getByLabel('耳标').fill('EAR-01')
  await mouseModal.getByLabel('品系').fill('C57BL/6')
  await mouseModal.locator('.ant-select').nth(0).click()
  await page.locator('.ant-select-dropdown:visible .ant-select-item-option-content')
    .filter({ hasText: /^WT$/ })
    .click()
  await mouseModal.locator('.ant-select').nth(1).click()
  await page.locator('.ant-select-dropdown:visible .ant-select-item-option-content')
    .filter({ hasText: /^M$/ })
    .click()
  await mouseModal.getByLabel('笼位').fill('A-01')
  await page.locator('.ant-modal:visible .ant-btn-primary').click()
  await expect(page.getByRole('cell', { name: 'E2E-M01', exact: true })).toBeVisible()

  const mouseRow = page.getByRole('row').filter({ hasText: 'E2E-M01' })
  await mouseRow.getByRole('button', { name: '实验数据与分析' }).click()
  await page.getByRole('button', { name: '添加生命周期事件' }).click()
  const eventDialog = page.getByRole('dialog', { name: '记录生命周期事件' })
  await eventDialog.locator('.ant-select').click()
  await page.locator('.ant-select-dropdown:visible .ant-select-item-option-content')
    .filter({ hasText: /^进入实验$/ })
    .click()
  await eventDialog.getByPlaceholder('备注（可选）').fill('闭环浏览器验收')
  await page.locator('.ant-modal:visible .ant-btn-primary').click()
  await expect(page.getByText(/· 闭环浏览器验收$/)).toBeVisible()
  await page.getByRole('button', { name: '新建实验记录' }).click()
  const experimentModal = page.getByRole('dialog', { name: '新建实验记录' })
  await experimentModal.getByLabel('实验名称').fill('E2E 小鼠关联旷场')
  await page.locator('.ant-modal:visible .ant-btn-primary').click()
  const experimentRow = page.getByRole('row').filter({ hasText: 'E2E 小鼠关联旷场' })
  await expect(experimentRow.getByText('第 1 次')).toBeVisible()
  await experimentRow.getByRole('button', { name: '追踪分析' }).click()
  await expect(page.getByRole('heading', { name: 'E2E 小鼠关联旷场' })).toBeVisible()
  // The current workflow deliberately sends an unassigned record to the
  // preprocessing workbench. Complete the technical subunit and formal
  // mouse/record/slot assignment before returning to the experiment.
  await expect(page.getByText('本条实验记录尚未分配视频')).toBeVisible()
  await page.getByRole('button', { name: '进入视频预处理' }).click()
  await expect(page.getByRole('heading', { name: '视频预处理' })).toBeVisible()
  await page.locator('input[type="file"][aria-label="视频文件夹选择器"]').setInputFiles(runtimeDir)
  await expect(page.getByRole('row').filter({ hasText: path.basename(videoPath) })).toBeVisible()
  await page.getByRole('button', { name: '执行预处理' }).click()
  await expect(page.getByText(/预处理完成，生成 4 个标准视频产物/)).toBeVisible()
  await page.getByRole('combobox', { name: '目标项目' }).click()
  await page.locator('.ant-select-dropdown:visible .ant-select-item-option-content')
    .filter({ hasText: '小鼠实验闭环验收' })
    .click()
  const outputRow = page.getByRole('row')
    .filter({ hasText: path.basename(videoPath) })
    .last()
  await outputRow.getByRole('combobox', { name: /目标小鼠/ }).click()
  await page.locator('.ant-select-dropdown:visible .ant-select-item-option-content')
    .filter({ hasText: 'E2E-M01' })
    .click()
  await outputRow.getByRole('combobox', { name: /所属实验/ }).click()
  await page.locator('.ant-select-dropdown:visible .ant-select-item-option-content')
    .filter({ hasText: 'OF' })
    .click()
  await outputRow.getByRole('button', { name: '分配' }).click()
  await expect(outputRow.getByText('已分配')).toBeVisible()
  await page.goBack()
  await expect(page.getByRole('heading', { name: 'E2E 小鼠关联旷场' })).toBeVisible()
  const calibrationEditor = page.getByLabel('装置区域标定编辑器')
  await expect(calibrationEditor).toBeVisible()
  await page.getByRole('button', { name: '放大' }).click()
  await page.getByRole('button', { name: '平移画面' }).click()
  await page.getByRole('button', { name: '平移画面' }).click()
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
  await expect(page.getByLabel('标尺真实长度')).toBeVisible()
  await page.getByRole('switch').click()
  await expect(page.getByRole('switch')).toBeChecked()
  await page.getByRole('button', { name: '保存标定并继续' }).click()
  await page.getByText('导入外部追踪结果', { exact: true }).click()
  await page.locator('input[type="file"][accept*=".csv"]').setInputFiles(trackingCsv)
  await page.getByRole('button', { name: '使用追踪结果开始分析' }).click()

  await expect(page.getByText('轨迹预览与质量检查')).toBeVisible()
  const trajectoryImage = page.getByAltText(/快速视频预览/)
  await expect(trajectoryImage).toBeVisible()
  await expect.poll(() => trajectoryImage.evaluate(
    node => (node as HTMLImageElement).naturalWidth,
  )).toBeGreaterThan(0)
  await page.getByRole('button', { name: '查看分析结果' }).click()
  await expect(page.getByText('旷场分析结果')).toBeVisible()
  await expect(page.getByText(/小鼠 E2E-M01/)).toBeVisible()
  await expect(page.getByText('当前分析版本')).toBeVisible()
  await expect.poll(() => page.getByAltText('最终分析轨迹图').evaluate(
    node => (node as HTMLImageElement).naturalWidth,
  )).toBeGreaterThan(0)
  await expect.poll(() => page.getByAltText('活动位置热度图').evaluate(
    node => (node as HTMLImageElement).naturalWidth,
  )).toBeGreaterThan(0)
})
