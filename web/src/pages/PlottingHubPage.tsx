import { useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Alert, Button, Card, Checkbox, Empty, Input, Popconfirm, Select, Space, Table, Tag, Typography, message } from 'antd'
import { DeleteOutlined, EditOutlined, PlusOutlined } from '@ant-design/icons'
import {
  createCuratedResultDataset, deleteResultDataset, exportCuratedResultTable, listResultDatasets,
  type ResultDataset,
} from '../api/plotting'
import { listProjects, type Project } from '../api/projects'
import { listProjectExperimentRecords } from '../api/experiments'
import {
  getMouseExperimentDatabase, listMice, type ExperimentDatabaseGroup,
  type Mouse, type MouseExperimentRecord,
} from '../api/mice'
import { listParadigms, type ParadigmDefinition } from '../api/workflows'

export default function PlottingHubPage() {
  const navigate = useNavigate()
  const [datasets, setDatasets] = useState<ResultDataset[]>([])
  const [loading, setLoading] = useState(true)
  const [projects, setProjects] = useState<Project[]>([])
  const [paradigms, setParadigms] = useState<ParadigmDefinition[]>([])
  const [projectId, setProjectId] = useState<number>()
  const [records, setRecords] = useState<MouseExperimentRecord[]>([])
  const [mice, setMice] = useState<Mouse[]>([])
  const [paradigm, setParadigm] = useState<string>()
  const [mouseIds, setMouseIds] = useState<number[]>([])
  const [curationStatus, setCurationStatus] = useState<Record<number, ExperimentDatabaseGroup | undefined>>({})
  const [candidateLoading, setCandidateLoading] = useState(false)
  const [sexFilter, setSexFilter] = useState<string>()
  const [genotypeFilter, setGenotypeFilter] = useState<string>()
  const [cageFilter, setCageFilter] = useState<string>()
  const [readinessFilter, setReadinessFilter] = useState<'all' | 'ready' | 'pending'>('all')
  const [datasetName, setDatasetName] = useState('')
  const [creating, setCreating] = useState(false)
  const selectionScopeRef = useRef('')

  useEffect(() => {
    Promise.all([listProjects(), listParadigms()])
      .then(([projectItems, paradigmItems]) => {
        setProjects(projectItems)
        setParadigms(paradigmItems)
      })
      .catch(() => message.error('加载实验类型和项目失败'))
    listResultDatasets()
      .then(setDatasets)
      .catch(() => message.error('加载绘图数据集失败'))
      .finally(() => setLoading(false))
  }, [])

  useEffect(() => {
    if (!projectId) {
      setRecords([])
      setMice([])
      setMouseIds([])
      setCurationStatus({})
      return
    }
    setCandidateLoading(true)
    Promise.all([listProjectExperimentRecords(projectId), listMice(projectId)])
      .then(([recordItems, mouseItems]) => {
        setRecords(recordItems)
        setMice(mouseItems)
      })
      .catch(() => message.error('加载逐鼠实验记录失败'))
      .finally(() => setCandidateLoading(false))
  }, [projectId])

  useEffect(() => {
    if (!paradigm || !projectId) return
    const candidates = Array.from(new Set(
      records.filter(item => item.paradigm === paradigm).map(item => item.mouse_db_id),
    ))
    if (!candidates.length) {
      setCurationStatus({})
      setMouseIds([])
      return
    }
    setCandidateLoading(true)
    Promise.all(candidates.map(async mouseId => {
      const groups = await getMouseExperimentDatabase(mouseId)
      return [mouseId, groups.find(item => item.paradigm === paradigm)] as const
    })).then(entries => {
      const next = Object.fromEntries(entries)
      setCurationStatus(next)
      const readyIds = new Set(
        entries.filter(([, group]) => group?.selection.status === 'ready').map(([id]) => id),
      )
      // 项目/实验类型改变时，默认纳入当前全部统计就绪小鼠。
      const scopeKey = `${projectId}:${paradigm}`
      setMouseIds(current => {
        if (selectionScopeRef.current !== scopeKey) {
          selectionScopeRef.current = scopeKey
          return Array.from(readyIds)
        }
        return current.filter(id => readyIds.has(id))
      })
    }).catch(() => message.error('加载小鼠统计就绪状态失败'))
      .finally(() => setCandidateLoading(false))
  }, [records, paradigm, projectId])

  const candidates = useMemo(() => {
    const recordsByMouse = new Map<number, MouseExperimentRecord[]>()
    records.filter(item => item.paradigm === paradigm).forEach(record => {
      recordsByMouse.set(record.mouse_db_id, [...(recordsByMouse.get(record.mouse_db_id) || []), record])
    })
    return mice.filter(mouse => recordsByMouse.has(mouse.id)).map(mouse => ({
      ...mouse,
      experimentRecords: recordsByMouse.get(mouse.id) || [],
      curation: curationStatus[mouse.id],
    }))
  }, [mice, records, paradigm, curationStatus])

  const filteredCandidates = useMemo(() => candidates.filter(mouse => {
    const ready = mouse.curation?.selection.status === 'ready'
    return (!sexFilter || mouse.sex === sexFilter)
      && (!genotypeFilter || mouse.genotype === genotypeFilter)
      && (!cageFilter || mouse.cage_id === cageFilter)
      && (readinessFilter === 'all' || (readinessFilter === 'ready' ? ready : !ready))
  }), [candidates, sexFilter, genotypeFilter, cageFilter, readinessFilter])

  const readyCandidateIds = candidates
    .filter(mouse => mouse.curation?.selection.status === 'ready')
    .map(mouse => mouse.id)
  const filteredReadyIds = filteredCandidates
    .filter(mouse => mouse.curation?.selection.status === 'ready')
    .map(mouse => mouse.id)
  const allFilteredReadySelected = filteredReadyIds.length > 0
    && filteredReadyIds.every(id => mouseIds.includes(id))
  const someFilteredReadySelected = filteredReadyIds.some(id => mouseIds.includes(id))

  const resetScope = () => {
    setProjectId(undefined)
    setRecords([])
    setMice([])
    setMouseIds([])
    setCurationStatus({})
    setSexFilter(undefined)
    setGenotypeFilter(undefined)
    setCageFilter(undefined)
    setReadinessFilter('all')
  }

  const createCombinedDataset = async () => {
    if (!mouseIds.length || !projectId || !paradigm) {
      message.warning('请选择实验类型和至少一只统计就绪的小鼠')
      return
    }
    setCreating(true)
    try {
      const dataset = await createCuratedResultDataset(
        projectId,
        paradigm,
        mouseIds,
        datasetName || `${paradigm} · ${mouseIds.length} 只小鼠`,
      )
      message.success('统计绘图数据集已创建')
      navigate(`/plotting/dataset/${dataset.id}`)
    } catch (error: any) {
      message.error(error?.response?.data?.detail || '创建数据集失败')
    } finally {
      setCreating(false)
    }
  }

  const exportSelected = async (format: 'long_csv' | 'wide_csv') => {
    if (!mouseIds.length || !projectId || !paradigm) {
      message.warning('请先选择实验类型和小鼠')
      return
    }
    try {
      const blob = await exportCuratedResultTable(projectId, paradigm, mouseIds, format, datasetName)
      const url = URL.createObjectURL(blob)
      const anchor = document.createElement('a')
      anchor.href = url
      anchor.download = `behaviorapp-results-${format}.csv`
      anchor.click()
      URL.revokeObjectURL(url)
      message.success('结果表格已导出')
    } catch (error: any) {
      message.error(error?.response?.data?.detail || '结果导出失败')
    }
  }

  const removeDataset = async (dataset: ResultDataset) => {
    try {
      await deleteResultDataset(dataset.id)
      setDatasets(current => current.filter(item => item.id !== dataset.id))
      message.success('候选数据集及其绘图产物已删除；原始分析结果未受影响')
    } catch (error: any) {
      message.error(error?.response?.data?.detail || '删除数据集失败')
    }
  }

  return (
    <div className="plotting-workspace">
      <Typography.Title level={4}>科研绘图</Typography.Title>
      <Typography.Paragraph type="secondary">
        先确定实验类型和项目。系统默认纳入项目中全部统计就绪的小鼠，
        也可以按性别、基因型和笼位快速形成统计范围。
      </Typography.Paragraph>
      <Card title="自由组装统计与绘图数据" style={{ marginBottom: 16 }}>
        <Space wrap style={{ marginBottom: 16 }}>
          <Select
            aria-label="统计实验类型"
            placeholder="1. 选择实验类型"
            value={paradigm}
            onChange={value => {
              setParadigm(value)
              resetScope()
            }}
            style={{ width: 230 }}
            optionFilterProp="label"
            options={paradigms.map(item => ({ value: item.code, label: `${item.name} (${item.code})` }))}
          />
          <Select
            aria-label="目标项目"
            placeholder="2. 选择项目"
            value={projectId}
            disabled={!paradigm}
            onChange={value => {
              setProjectId(value)
              setMouseIds([])
              setSexFilter(undefined)
              setGenotypeFilter(undefined)
              setCageFilter(undefined)
              setReadinessFilter('all')
            }}
            style={{ width: 240 }}
            optionFilterProp="label"
            options={projects.map(item => ({ value: item.id, label: item.name }))}
          />
        </Space>

        {projectId && paradigm && (
          <>
            <Alert
              showIcon
              type="info"
              message={`已选择 ${mouseIds.length} / ${readyCandidateIds.length} 只统计就绪小鼠`}
              description="重复实验的合并规则来自小鼠实验数据库；待整理或结果已更新的小鼠不会被纳入。"
              style={{ marginBottom: 12 }}
            />
            <Space wrap style={{ marginBottom: 12 }}>
              <Select
                allowClear
                aria-label="按性别筛选"
                placeholder="按性别筛选"
                value={sexFilter}
                onChange={setSexFilter}
                style={{ width: 150 }}
                options={Array.from(new Set(candidates.map(item => item.sex).filter(Boolean)))
                  .map(value => ({ value, label: value === 'M' ? '雄性 (M)' : value === 'F' ? '雌性 (F)' : value }))}
              />
              <Select
                allowClear
                aria-label="按基因型筛选"
                placeholder="按基因型筛选"
                value={genotypeFilter}
                onChange={setGenotypeFilter}
                style={{ width: 170 }}
                options={Array.from(new Set(candidates.map(item => item.genotype).filter(Boolean)))
                  .map(value => ({ value, label: value }))}
              />
              <Select
                allowClear
                showSearch
                aria-label="按笼位筛选"
                placeholder="按笼位筛选"
                value={cageFilter}
                onChange={setCageFilter}
                style={{ width: 170 }}
                options={Array.from(new Set(candidates.map(item => item.cage_id).filter(Boolean)))
                  .map(value => ({ value, label: value }))}
              />
              <Select
                aria-label="按整理状态筛选"
                value={readinessFilter}
                onChange={setReadinessFilter}
                style={{ width: 170 }}
                options={[
                  { value: 'all', label: '全部整理状态' },
                  { value: 'ready', label: '仅统计就绪' },
                  { value: 'pending', label: '仅待整理/已过期' },
                ]}
              />
              <Button onClick={() => setMouseIds(filteredReadyIds)}>仅选择筛选结果</Button>
              <Button onClick={() => setMouseIds(readyCandidateIds)}>选择全部可用小鼠</Button>
              <Button onClick={() => setMouseIds([])}>清空选择</Button>
            </Space>
            <Table
              rowKey="id"
              size="small"
              loading={candidateLoading}
              dataSource={filteredCandidates}
              pagination={{ pageSize: 10, showSizeChanger: true }}
              rowSelection={{
                selectedRowKeys: mouseIds,
                preserveSelectedRowKeys: true,
                getCheckboxProps: (mouse: (typeof candidates)[number]) => ({
                  disabled: mouse.curation?.selection.status !== 'ready',
                }),
                // The component's default header action is page-local. Keep
                // selection in application state across filters and pages.
                columnTitle: (
                  <Checkbox
                    aria-label="跨页全选筛选结果"
                    title="选择当前筛选下的全部统计就绪小鼠（跨分页）"
                    checked={allFilteredReadySelected}
                    indeterminate={!allFilteredReadySelected && someFilteredReadySelected}
                    onChange={event => setMouseIds(event.target.checked ? filteredReadyIds : [])}
                  />
                ),
                onSelect: (mouse: (typeof candidates)[number], selected: boolean) => setMouseIds(current => (
                  selected
                    ? Array.from(new Set([...current, mouse.id]))
                    : current.filter(id => id !== mouse.id)
                )),
              }}
              locale={{ emptyText: '该项目中没有这种实验记录' }}
              style={{ marginBottom: 16 }}
            >
              <Table.Column title="小鼠" dataIndex="mouse_id" />
              <Table.Column title="性别" dataIndex="sex" width={90} render={(value: string) => value || '—'} />
              <Table.Column title="基因型" dataIndex="genotype" width={110} render={(value: string) => value || '—'} />
              <Table.Column title="笼位" dataIndex="cage_id" width={110} render={(value: string) => value || '—'} />
              <Table.Column
                title="完整实验"
                width={100}
                render={(_: unknown, mouse: typeof candidates[number]) => mouse.experimentRecords.length}
              />
              <Table.Column
                title="统计规则"
                width={170}
                render={(_: unknown, mouse: typeof candidates[number]) => {
                  const selection = mouse.curation?.selection
                  return selection?.status === 'ready'
                    ? <Tag color="green">{selection.aggregation_method}</Tag>
                    : <Tag color="orange">{selection?.status === 'stale' ? '结果已更新' : '重复实验待整理'}</Tag>
                }}
              />
            </Table>
          </>
        )}

        <Space wrap>
          <Input
            placeholder="数据集名称（可选）"
            value={datasetName}
            onChange={event => setDatasetName(event.target.value)}
            style={{ width: 220 }}
            disabled={!projectId || !paradigm}
          />
          <Button disabled={!mouseIds.length} onClick={() => exportSelected('long_csv')}>
            导出长表 CSV
          </Button>
          <Button disabled={!mouseIds.length} onClick={() => exportSelected('wide_csv')}>
            导出宽表 CSV
          </Button>
          <Button
            type="primary"
            icon={<PlusOutlined />}
            loading={creating}
            disabled={!mouseIds.length}
            onClick={createCombinedDataset}
          >
            创建统计数据集
          </Button>
        </Space>
      </Card>
      <Card>
        {datasets.length === 0 && !loading ? (
          <Empty description="还没有统计绘图数据集，请先选择逐鼠实验记录创建数据集" />
        ) : (
          <Table dataSource={datasets} rowKey="id" loading={loading}>
            <Table.Column title="数据集" dataIndex="name" />
            <Table.Column
              title="范式"
              dataIndex="paradigm"
              width={100}
              render={(value: string) => <Tag color="cyan">{value}</Tag>}
            />
            <Table.Column title="数据行" dataIndex="row_count" width={100} />
            <Table.Column
              title="状态"
              dataIndex="status"
              width={100}
              render={(value: string) => <Tag color="green">{value}</Tag>}
            />
            <Table.Column
              title="操作"
              width={220}
              render={(_: unknown, row: ResultDataset) => (
                <Space>
                  <Button
                    icon={<EditOutlined />}
                    onClick={() => navigate(`/plotting/dataset/${row.id}`)}
                  >
                    打开绘图
                  </Button>
                  <Popconfirm
                    title="删除这个候选数据集？"
                    description="将同时删除其绘图项目和导出文件，不影响小鼠实验记录与分析结果。"
                    okText="删除"
                    cancelText="取消"
                    okButtonProps={{ danger: true }}
                    onConfirm={() => removeDataset(row)}
                  >
                    <Button danger icon={<DeleteOutlined />}>删除</Button>
                  </Popconfirm>
                </Space>
              )}
            />
          </Table>
        )}
      </Card>
    </div>
  )
}
