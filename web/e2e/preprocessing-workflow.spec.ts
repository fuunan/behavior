import { expect, test } from '@playwright/test'
import { spawn, spawnSync, type ChildProcess } from 'node:child_process'
import { mkdirSync, mkdtempSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import path from 'node:path'
import { prepareDatabase } from './database'

let backend: ChildProcess
let runtimeDir: string
let videoPath: string
let videoFolder: string
let seedExperimentId: number
let seedProjectId: number
let seedMouseIds: number[]
let emptyExperimentId: number
let emptyRecordId: number
let trackingCsv: string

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

function createSyntheticVideo() {
  videoFolder = path.join(runtimeDir, 'selected-folder')
  const nestedFolder = path.join(videoFolder, 'phase-a')
  mkdirSync(nestedFolder, { recursive: true })
  videoPath = path.join(nestedFolder, 'multi-mouse.avi')
  const script = [
    'import cv2, numpy as np, sys',
    'p=sys.argv[1]',
    "w=cv2.VideoWriter(p, cv2.VideoWriter_fourcc(*'MJPG'), 10.0, (96,80))",
    'assert w.isOpened()',
    'colors=[(20,20,180),(20,180,20),(180,20,20),(120,120,20)]',
    'for i in range(16):',
    ' f=np.zeros((80,96,3),dtype=np.uint8)',
    ' f[:40,:48]=colors[0]; f[:40,48:]=colors[1]',
    ' f[40:,:48]=colors[2]; f[40:,48:]=colors[3]',
    ' cv2.circle(f,(8+i,8+i%20),3,(255,255,255),-1); w.write(f)',
    'w.release()',
  ].join('\n')
  const result = spawnSync(
    process.platform === 'win32' ? 'python' : 'python3',
    ['-c', script, videoPath],
    { encoding: 'utf8' },
  )
  if (result.status !== 0) throw new Error(result.stderr)
}

async function seedProject() {
  const project = await api('/projects', {
    method: 'POST',
    body: JSON.stringify({ name: '预处理浏览器验收' }),
  })
  seedProjectId = project.id
  const mice = []
  for (let index = 1; index <= 4; index += 1) {
    mice.push(await api(`/mice?project_id=${project.id}`, {
      method: 'POST',
      body: JSON.stringify({
        mouse_id: `VIDEO-${index}`,
        genotype: index <= 2 ? 'WT' : 'KO',
      }),
    }))
  }
  seedMouseIds = mice.map(mouse => mouse.id)
  const emptyRecord = await api(`/mice/${seedMouseIds[0]}/experiments`, {
    method: 'POST',
    body: JSON.stringify({
      name: '未分配入口验收',
      paradigm: 'OF',
      performed_at: '2026-07-25T10:00:00.000Z',
    }),
  })
  emptyExperimentId = emptyRecord.experiment_id
  emptyRecordId = emptyRecord.id
}

test.beforeAll(async () => {
  runtimeDir = mkdtempSync(path.join(tmpdir(), 'behaviorapp-preprocess-e2e-'))
  createSyntheticVideo()
  trackingCsv = path.join(runtimeDir, 'tracking.csv')
  writeFileSync(
    trackingCsv,
    [
      'X,Y',
      ...Array.from({ length: 16 }, (_, frame) => `${20 + frame * 2},${20 + frame}`),
    ].join('\n'),
  )
  const projectRoot = path.resolve(process.cwd(), '..')
  const databaseUrl = windowsSqliteUrl(
    path.join(runtimeDir, 'preprocessing-e2e.db'),
  )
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
  await seedProject()
})

test.afterAll(() => {
  backend?.kill()
})

test('unassigned experiment sends the researcher to preprocessing instead of path import', async ({ page }) => {
  await page.goto(`/workspace/${emptyExperimentId}?record_id=${emptyRecordId}`)
  await expect(page.getByText('本条实验记录尚未分配视频')).toBeVisible()
  await expect(page.getByPlaceholder('输入视频文件或文件夹路径')).not.toBeVisible()
  await page.getByRole('button', { name: '进入视频预处理' }).click()
  await expect(page.getByRole('heading', { name: '视频预处理' })).toBeVisible()
})

test('researcher preprocesses a multi-mouse video before assigning mice', async ({ page }) => {
  await page.goto('/')
  await page.getByRole('menuitem', { name: /视频预处理/ }).click()
  await expect(page.getByRole('heading', { name: '视频预处理' })).toBeVisible()

  await page.locator('input[type="file"]').setInputFiles(videoFolder)
  await expect(page.getByRole('cell', { name: /phase-a\/multi-mouse\.avi/ })).toBeVisible()
  await expect(page.getByText(/96×80 · 10 FPS/)).toBeVisible()
  await expect(page.getByText(/原片保持只读/)).toBeVisible()
  await expect(page.getByRole('slider', { name: '视频切点时间轴' })).toBeVisible()
  await expect.poll(() => page.getByAltText('原始视频时间轴预览帧').evaluate(
    node => (node as HTMLImageElement).naturalWidth,
  )).toBeGreaterThan(0)
  const timeline = page.getByRole('slider', { name: '视频切点时间轴' })
  const timelineBox = await timeline.boundingBox()
  if (!timelineBox) throw new Error('Preprocessing timeline is not visible')
  await page.getByRole('button', { name: '在当前位置添加切点' }).click()
  await timeline.click({ position: { x: timelineBox.width * 0.8, y: timelineBox.height * 0.5 } })
  await page.getByRole('button', { name: '在当前位置添加切点' }).click()
  await expect(page.getByText('T01', { exact: true })).toBeVisible()
  await page.getByRole('button', { name: /multi-mouse\.avi 编辑素材档案/ }).click()
  await page.getByLabel('Raw 显示名称').fill('四鼠同录原片')
  await page.getByLabel('Raw 素材标签').fill('三箱, 四鼠同录')
  await page.getByLabel('Raw 采集说明').fill('浏览器端到端采集记录')
  await page.getByRole('button', { name: '保存档案' }).click()
  await expect(page.getByText('四鼠同录原片', { exact: true })).toBeVisible()

  await page.getByRole('button', { name: '执行预处理' }).click()
  await expect(page.getByText(/预处理完成，生成 4 个标准视频产物/)).toBeVisible()
  await expect(page.getByText('Q01-R1C1 左上', { exact: true })).toBeVisible()
  await expect(page.getByText('Q04-R2C2 右下', { exact: true })).toBeVisible()

  await page.getByRole('combobox', { name: '目标项目' }).click()
  await page.locator('.ant-select-dropdown:visible .ant-select-item-option-content')
    .filter({ hasText: '预处理浏览器验收' })
    .click()

  const outputRows = page.getByRole('row').filter({ hasText: /R[12]C[12]/ })
  await expect(outputRows).toHaveCount(4)
  for (let index = 0; index < 4; index += 1) {
    const row = outputRows.nth(index)
    const mouseSelect = row.getByRole('combobox', { name: /目标小鼠/ })
    await mouseSelect.click()
    await mouseSelect.fill(`VIDEO-${index + 1}`)
    await page.keyboard.press('Enter')
    const experimentSelect = row.getByRole('combobox', { name: /所属实验/ })
    await experimentSelect.click()
    await page.locator('.ant-select-dropdown:visible .ant-select-item-option-content')
      .filter({ hasText: '为该小鼠新建实验记录' })
      .click()
    const experimentDialog = page.getByRole('dialog', { name: '为目标小鼠新建实验记录' })
    await expect(experimentDialog).toBeVisible()
    await experimentDialog.getByRole('button', { name: '确 定' }).click()
    await expect(page.getByRole('dialog', { name: '为目标小鼠新建实验记录' })).not.toBeVisible()
  }
  await page.getByRole('button', { name: '保存采集记录并批量分配' }).click()
  await page.getByLabel('采集记录名称').fill('四鼠旷场采集记录')
  await page.getByRole('button', { name: '保存并确认分配' }).click()
  await expect(page.getByText(/采集记录已保存，并确认 4 条自动分配/)).toBeVisible()
  await expect(page.getByText('已分配')).toHaveCount(4)
  await page.getByRole('button', { name: /multi-mouse\.avi 查看实验去向/ }).click()
  await expect(page.getByText(/形成 4 条正式实验分配/)).toBeVisible()
  await expect(page.getByText(/小鼠 VIDEO-1/)).toBeVisible()
  await page.locator('.ant-drawer-close').click()

  await page.getByTitle('多鼠视频网格分割').click()
  await page.getByText('单视频活动区域掩膜', { exact: true }).click()
  await expect(page.getByLabel('活动区域掩膜编辑器')).toBeVisible()
  await page.getByRole('button', { name: '执行预处理' }).click()
  await expect(page.getByText('活动区域掩膜已生成并绑定到视频产物')).toBeVisible()
  await expect(page.getByText('活动掩膜', { exact: true })).toBeVisible()

  await page.getByRole('combobox', { name: '掩膜形状' }).press('ArrowDown')
  await page.locator('.ant-select-dropdown:visible .ant-select-item-option-content')
    .filter({ hasText: '多边形区域（十字高架/自定义）' })
    .click()
  await expect(page.getByText(/轮廓已固定.*拖动 12 个控制点/)).toBeVisible()
  const maskCanvas = page.getByLabel('活动区域掩膜编辑器')
  const canvasBox = await maskCanvas.boundingBox()
  if (!canvasBox) throw new Error('Mask editor canvas is not visible')
  await page.mouse.move(
    canvasBox.x + canvasBox.width * 0.42,
    canvasBox.y + canvasBox.height * 0.05,
  )
  await page.mouse.down()
  await page.mouse.move(
    canvasBox.x + canvasBox.width * 0.44,
    canvasBox.y + canvasBox.height * 0.08,
  )
  await page.mouse.up()
  await expect(page.getByText(/拖动 12 个控制点/)).toBeVisible()
  await page.getByRole('button', { name: '放大掩膜画面' }).click()
  await expect(page.getByText('125%', { exact: true })).toBeVisible()
  await page.getByRole('button', { name: '平移画面' }).click()
  await expect(page.getByText(/拖动画面查看细节/)).toBeVisible()
  await page.getByRole('button', { name: '重置视图' }).click()
  await expect(page.getByText('100%', { exact: true })).toBeVisible()

  const records = await api(`/experiments/records?project_id=${seedProjectId}`)
  seedExperimentId = records[0].experiment_id
  await page.goto('/')
  await page.evaluate((experimentId) => {
    window.history.pushState({}, '', `/workspace/${experimentId}`)
    window.dispatchEvent(new PopStateEvent('popstate'))
  }, seedExperimentId)
  await expect(page.getByText('旷场装置标定')).toBeVisible()
  await expect(page.getByLabel('装置区域标定编辑器')).toBeVisible()
  await expect(page.getByText('导入与整理实验视频')).not.toBeVisible()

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
  await page.getByText('导入外部追踪结果', { exact: true }).click()
  await page.locator('input[type="file"][accept*=".csv"]').setInputFiles(trackingCsv)
  await expect(page.getByText('tracking.csv', { exact: true })).toBeVisible()
  await page.getByRole('button', { name: '使用追踪结果开始分析' }).click()
  await expect(page.getByText('轨迹预览与质量检查')).toBeVisible()
  await page.getByRole('button', { name: '查看分析结果' }).click()
  await expect(page.getByText('旷场分析结果')).toBeVisible()
  await page.getByRole('button', { name: '进入统计分析与绘图' }).click()

  await expect(page.getByRole('heading', { name: '科研绘图' })).toBeVisible()
  await page.getByRole('combobox', { name: '统计实验类型' }).click()
  await page.locator('.ant-select-dropdown:visible .ant-select-item-option-content')
    .filter({ hasText: '旷场 (OF)' })
    .click()
  await page.getByRole('combobox', { name: '目标项目' }).click()
  await page.locator('.ant-select-dropdown:visible .ant-select-item-option-content')
    .filter({ hasText: '预处理浏览器验收' })
    .click()
  await expect(page.getByText('已选择 1 / 1 只统计就绪小鼠')).toBeVisible()
  await page.getByRole('button', { name: '创建统计数据集' }).click()
  await expect(page.getByText('科研绘图工作区')).toBeVisible()
  await page.getByRole('button', { name: '生成推荐图' }).click()
  await expect(page.getByText('已渲染')).toBeVisible()
  await expect(page.getByRole('img', { name: /behavioral outcomes/ })).toBeVisible()
  await expect(page.getByRole('link', { name: '数据 CSV' })).toBeVisible()
  await expect(page.getByRole('link', { name: '绘图配方' })).toBeVisible()
  await expect(page.getByRole('link', { name: '统计报告' })).toBeVisible()
})
