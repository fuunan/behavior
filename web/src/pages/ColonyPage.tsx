import { useEffect, useMemo, useState, type ChangeEvent, type ComponentType, type Key } from 'react'
import { useSearchParams, useNavigate } from 'react-router-dom'
import { Alert, Table, Card, Button, Modal, Form, Input, InputNumber, Select, Space, Tag, message, Drawer, Row, Col, Typography, Popconfirm, DatePicker, Upload, Divider, Timeline, Empty } from 'antd'
import { PlusOutlined, EditOutlined, ExperimentOutlined, DeleteOutlined, DownloadOutlined, UploadOutlined, HistoryOutlined } from '@ant-design/icons'
import dayjs from 'dayjs'
import { listProjects, Project } from '../api/projects'
import {
  listMice, createMouse, updateMouse, batchUpdate, addLifeEvent,
  batchAddLifeEvent, deleteMouse, importMice, exportMice,
  listMouseExperiments, createMouseExperiment, updateMouseExperiment,
  deleteMouseExperiment, Mouse, type MouseExperimentRecord,
  getMouseExperimentDatabase, saveMouseResultSelection,
  type ExperimentDatabaseGroup,
} from '../api/mice'

const { Text } = Typography
const GridCol = Col as ComponentType<any>

const STATUS_MAP: Record<string, { label: string; color: string }> = {
  active: { label: '活跃', color: 'green' },
  breeding: { label: '配种中', color: 'blue' },
  sacrificed: { label: '已处死', color: 'red' },
  died: { label: '已死亡', color: 'default' },
}

export default function ColonyPage() {
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  const preselectedProject = searchParams.get('project_id') || searchParams.get('project')

  const [projects, setProjects] = useState<Project[]>([])
  const [selectedProject, setSelectedProject] = useState<number | null>(preselectedProject ? Number(preselectedProject) : null)
  // URL参数变化时同步选中项目（跨页跳转时必须）
  useEffect(() => {
    if (preselectedProject) setSelectedProject(Number(preselectedProject))
  }, [preselectedProject])
  const [mice, setMice] = useState<Mouse[]>([])
  const [loading, setLoading] = useState(false)
  const [selectedRows, setSelectedRows] = useState<number[]>([])
  const [addOpen, setAddOpen] = useState(false)
  const [editingMouse, setEditingMouse] = useState<Mouse | null>(null)
  const [detailMouse, setDetailMouse] = useState<Mouse | null>(null)
  const [filterGenotype, setFilterGenotype] = useState<string | undefined>()
  const [filterSex, setFilterSex] = useState<string | undefined>()
  const [batchCage, setBatchCage] = useState('')
  const [batchStatus, setBatchStatus] = useState('')
  const [eventOpen, setEventOpen] = useState(false)
  const [eventType, setEventType] = useState('进入实验')
  const [eventDate, setEventDate] = useState(dayjs())
  const [eventDetail, setEventDetail] = useState('')
  const [experimentRecords, setExperimentRecords] = useState<MouseExperimentRecord[]>([])
  const [databaseGroups, setDatabaseGroups] = useState<ExperimentDatabaseGroup[]>([])
  const [selectedParadigm, setSelectedParadigm] = useState<string>()
  const [curationMethod, setCurationMethod] = useState<ExperimentDatabaseGroup['selection']['aggregation_method']>('mean')
  const [recordSemantics, setRecordSemantics] = useState<ExperimentDatabaseGroup['selection']['record_semantics']>('replicate')
  const [curatedRecordIds, setCuratedRecordIds] = useState<number[]>([])
  const [curationSaving, setCurationSaving] = useState(false)
  const [experimentLoading, setExperimentLoading] = useState(false)
  const [experimentOpen, setExperimentOpen] = useState(false)
  const [editingExperiment, setEditingExperiment] = useState<MouseExperimentRecord | null>(null)
  const [form] = Form.useForm()
  const [experimentForm] = Form.useForm()

  useEffect(() => { listProjects().then(setProjects).catch(() => {}) }, [])

  useEffect(() => {
    if (!selectedProject) { setMice([]); return }
    setLoading(true)
    listMice(selectedProject, { genotype: filterGenotype, sex: filterSex }).then(setMice).catch(() => message.error('加载失败')).finally(() => setLoading(false))
  }, [selectedProject, filterGenotype, filterSex])

  useEffect(() => {
    if (!detailMouse) {
      setExperimentRecords([])
      setDatabaseGroups([])
      return
    }
    setExperimentLoading(true)
    Promise.all([
      listMouseExperiments(detailMouse.id),
      getMouseExperimentDatabase(detailMouse.id),
    ])
      .then(([records, groups]) => {
        setExperimentRecords(records)
        setDatabaseGroups(groups)
        setSelectedParadigm(current => (
          current && groups.some(item => item.paradigm === current)
            ? current : groups[0]?.paradigm
        ))
      })
      .catch(() => message.error('加载小鼠实验档案失败'))
      .finally(() => setExperimentLoading(false))
  }, [detailMouse?.id])

  const activeDatabaseGroup = useMemo(
    () => databaseGroups.find(item => item.paradigm === selectedParadigm),
    [databaseGroups, selectedParadigm],
  )

  useEffect(() => {
    if (!activeDatabaseGroup) return
    const selection = activeDatabaseGroup.selection
    setCurationMethod(selection.aggregation_method)
    setRecordSemantics(selection.record_semantics)
    setCuratedRecordIds(
      selection.included_record_ids.length
        ? selection.included_record_ids
        : activeDatabaseGroup.records.filter(item => item.has_result).map(item => item.id),
    )
  }, [activeDatabaseGroup])

  const reload = async () => {
    if (!selectedProject) return
    const data = await listMice(selectedProject, {
      genotype: filterGenotype,
      sex: filterSex,
    })
    setMice(data)
    if (detailMouse) {
      setDetailMouse(data.find(item => item.id === detailMouse.id) || null)
    }
  }

  const handleSave = async () => {
    const vals = await form.validateFields()
    try {
      const payload = {
        ...vals,
        birth_date: vals.birth_date ? vals.birth_date.format('YYYY-MM-DD') : null,
        wean_date: vals.wean_date ? vals.wean_date.format('YYYY-MM-DD') : null,
      }
      if (editingMouse) {
        await updateMouse(editingMouse.id, payload)
        message.success('小鼠信息已更新')
      } else {
        await createMouse(selectedProject!, payload)
        message.success('添加成功')
      }
      setAddOpen(false)
      setEditingMouse(null)
      form.resetFields()
      await reload()
    } catch (error: any) {
      message.error(error?.response?.data?.detail || '保存失败')
    }
  }

  const openAdd = () => {
    setEditingMouse(null)
    form.resetFields()
    form.setFieldsValue({ status: 'active' })
    setAddOpen(true)
  }

  const openEdit = (mouse: Mouse) => {
    setEditingMouse(mouse)
    form.setFieldsValue({
      ...mouse,
      birth_date: mouse.birth_date ? dayjs(mouse.birth_date) : null,
      wean_date: mouse.wean_date ? dayjs(mouse.wean_date) : null,
    })
    setAddOpen(true)
  }

  const handleBatchCage = async () => {
    if (!batchCage || !selectedRows.length) return
    await batchUpdate(selectedRows, { cage_id: batchCage })
    message.success(`已更新 ${selectedRows.length} 只小鼠笼位`)
    await reload()
    setBatchCage('')
  }

  const handleBatchStatus = async (status: string) => {
    if (!selectedRows.length) return
    await batchUpdate(selectedRows, { status })
    message.success(`已更新 ${selectedRows.length} 只小鼠状态`)
    await reload()
  }

  const handleLifeEvent = async () => {
    const targets = detailMouse ? [detailMouse.id] : selectedRows
    if (!targets.length) return
    const event = {
      event_date: eventDate.format('YYYY-MM-DD'),
      event_type: eventType,
      detail: eventDetail,
    }
    try {
      if (detailMouse) await addLifeEvent(detailMouse.id, event)
      else await batchAddLifeEvent(targets, event)
      message.success(`已记录 ${targets.length} 只小鼠的生命周期事件`)
      setEventOpen(false)
      setEventDetail('')
      await reload()
    } catch {
      message.error('生命周期事件保存失败')
    }
  }

  const handleDelete = async (mouse: Mouse) => {
    try {
      await deleteMouse(mouse.id)
      message.success('小鼠已删除')
      await reload()
    } catch (error: any) {
      message.error(error?.response?.data?.detail || '删除失败')
    }
  }

  const reloadExperimentRecords = async () => {
    if (!detailMouse) return
    const [records, groups] = await Promise.all([
      listMouseExperiments(detailMouse.id),
      getMouseExperimentDatabase(detailMouse.id),
    ])
    setExperimentRecords(records)
    setDatabaseGroups(groups)
  }

  const saveCuration = async () => {
    if (!detailMouse || !activeDatabaseGroup) return
    setCurationSaving(true)
    try {
      const updated = await saveMouseResultSelection(
        detailMouse.id,
        activeDatabaseGroup.paradigm,
        {
          record_semantics: activeDatabaseGroup.paradigm === 'BARNES' ? 'protocol' : recordSemantics,
          aggregation_method: curationMethod,
          included_record_ids: curatedRecordIds,
        },
      )
      setDatabaseGroups(current => current.map(item => (
        item.paradigm === updated.paradigm ? updated : item
      )))
      message.success('统计纳入规则已保存')
    } catch (error: any) {
      message.error(error?.response?.data?.detail || '保存统计纳入规则失败')
    } finally {
      setCurationSaving(false)
    }
  }

  const openExperimentCreate = () => {
    setEditingExperiment(null)
    experimentForm.resetFields()
    experimentForm.setFieldsValue({
      paradigm: 'OF',
      performed_at: dayjs(),
      status: 'pending',
    })
    setExperimentOpen(true)
  }

  const openExperimentEdit = (record: MouseExperimentRecord) => {
    setEditingExperiment(record)
    experimentForm.setFieldsValue({
      ...record,
      performed_at: record.performed_at ? dayjs(record.performed_at) : null,
    })
    setExperimentOpen(true)
  }

  const handleExperimentSave = async () => {
    if (!detailMouse) return
    const values = await experimentForm.validateFields()
    const payload = {
      ...values,
      performed_at: values.performed_at.toISOString(),
    }
    try {
      if (editingExperiment) {
        await updateMouseExperiment(
          detailMouse.id,
          editingExperiment.id,
          {
            experiment_name: payload.experiment_name,
            paradigm: payload.paradigm,
            performed_at: payload.performed_at,
            repeat_number: payload.repeat_number,
            status: payload.status,
            notes: payload.notes || '',
          },
        )
        message.success('实验记录已更新')
      } else {
        await createMouseExperiment(detailMouse.id, {
          ...payload,
          name: payload.experiment_name,
        })
        message.success('实验记录已创建并归档到该小鼠')
      }
      setExperimentOpen(false)
      setEditingExperiment(null)
      await reloadExperimentRecords()
    } catch (error: any) {
      message.error(error?.response?.data?.detail || '实验记录保存失败')
    }
  }

  const handleExperimentDelete = async (record: MouseExperimentRecord) => {
    if (!detailMouse) return
    try {
      await deleteMouseExperiment(detailMouse.id, record.id)
      message.success('实验记录已删除')
      await reloadExperimentRecords()
    } catch (error: any) {
      message.error(error?.response?.data?.detail || '删除失败')
    }
  }

  const handleExport = async () => {
    if (!selectedProject) return
    const data = await exportMice(selectedProject)
    const escape = (value: unknown) => `"${String(value ?? '').replace(/"/g, '""')}"`
    const csv = [
      data.columns.map(escape).join(','),
      ...data.rows.map(row => data.columns.map(column => escape(row[column])).join(',')),
    ].join('\r\n')
    const link = document.createElement('a')
    link.href = URL.createObjectURL(new Blob(['\ufeff', csv], { type: 'text/csv;charset=utf-8' }))
    link.download = `mice-project-${selectedProject}.csv`
    link.click()
    URL.revokeObjectURL(link.href)
  }

  const handleImportFile = async (file: File) => {
    if (!selectedProject) return false
    try {
      const text = await file.text()
      const lines = text.replace(/^\ufeff/, '').split(/\r?\n/).filter(Boolean)
      const columns = lines[0].split(',').map(value => value.replace(/^"|"$/g, '').trim())
      const rows = lines.slice(1).map(line => {
        const values = line.split(',').map(value => value.replace(/^"|"$/g, '').trim())
        return Object.fromEntries(columns.map((column, index) => [column, values[index] || '']))
      })
      const result = await importMice(selectedProject, rows)
      if (result.errors?.length) {
        message.warning(`导入 ${result.created_ids.length} 只，${result.errors.length} 行失败`)
      } else {
        message.success(`成功导入 ${result.created_ids.length} 只小鼠`)
      }
      await reload()
    } catch {
      message.error('CSV 导入失败')
    }
    return false
  }

  const columns = [
    { title: '名称', dataIndex: 'mouse_id', width: 120 },
    { title: '品系', dataIndex: 'strain_name', width: 100 },
    { title: '基因型', dataIndex: 'genotype', width: 80, render: (v: string) => <Tag>{v || '—'}</Tag> },
    { title: '性别', dataIndex: 'sex', width: 60 },
    { title: '笼位', dataIndex: 'cage_id', width: 100 },
    { title: '状态', dataIndex: 'status', width: 100, render: (v: string) => { const s = STATUS_MAP[v] || { label: v, color: 'default' }; return <Tag color={s.color}>{s.label}</Tag> } },
    { title: '操作', width: 240, render: (_: any, r: Mouse) => (
      <Space>
        <Button type="link" size="small" onClick={() => setDetailMouse(r)}>详情</Button>
        <Button type="link" size="small" icon={<EditOutlined />} onClick={() => openEdit(r)}>编辑</Button>
        <Button type="link" size="small" icon={<ExperimentOutlined />}
          onClick={() => setDetailMouse(r)}>实验数据与分析</Button>
        <Popconfirm title="确认删除这只小鼠？" onConfirm={() => handleDelete(r)}>
          <Button type="link" size="small" danger icon={<DeleteOutlined />}>删除</Button>
        </Popconfirm>
      </Space>
    )},
  ]

  return (
    <div>
      <h2>小鼠管理</h2>
      <div style={{ margin: '16px 0', display: 'flex', gap: 12, flexWrap: 'wrap', alignItems: 'center' }}>
        <Select placeholder="选择项目" value={selectedProject} onChange={setSelectedProject} style={{ width: 200 }} options={projects.map((p) => ({ label: p.name, value: p.id }))} />
        <Select placeholder="基因型" allowClear value={filterGenotype} onChange={setFilterGenotype} style={{ width: 100 }} options={['WT', 'HET', 'KO', 'HOM'].map((g) => ({ label: g, value: g }))} />
        <Select placeholder="性别" allowClear value={filterSex} onChange={setFilterSex} style={{ width: 80 }} options={[{ label: 'M', value: 'M' }, { label: 'F', value: 'F' }]} />
        <Button type="primary" icon={<PlusOutlined />} onClick={openAdd} disabled={!selectedProject}>添加小鼠</Button>
        <Upload accept=".csv" showUploadList={false} beforeUpload={handleImportFile} disabled={!selectedProject}>
          <Button icon={<UploadOutlined />} disabled={!selectedProject}>导入 CSV</Button>
        </Upload>
        <Button icon={<DownloadOutlined />} onClick={handleExport} disabled={!selectedProject}>导出 CSV</Button>
      </div>

      {selectedRows.length > 0 && (
        <div style={{ margin: '12px 0', display: 'flex', gap: 8, alignItems: 'center' }}>
          <Text>已选 {selectedRows.length} 只</Text>
          <Input placeholder="新笼位号" size="small" style={{ width: 120 }} value={batchCage} onChange={(e) => setBatchCage(e.target.value)} onPressEnter={handleBatchCage} />
          <Button size="small" onClick={handleBatchCage}>改笼位</Button>
          <Select placeholder="改状态" size="small" style={{ width: 100 }} value={batchStatus} onChange={(v) => { setBatchStatus(v); handleBatchStatus(v) }} options={Object.entries(STATUS_MAP).map(([k, v]) => ({ label: v.label, value: k }))} />
          <Button size="small" icon={<HistoryOutlined />} onClick={() => { setDetailMouse(null); setEventOpen(true) }}>记生命周期事件</Button>
        </div>
      )}

      <Table rowKey="id" dataSource={mice} columns={columns} loading={loading} rowSelection={{ selectedRowKeys: selectedRows, onChange: (keys: Key[]) => setSelectedRows(keys as number[]) }} size="small" />

      <Modal title={editingMouse ? '编辑小鼠' : '添加小鼠'} open={addOpen} onOk={handleSave} onCancel={() => { setAddOpen(false); setEditingMouse(null) }}>
        <Form form={form} layout="vertical">
          <Form.Item name="mouse_id" label="小鼠名称" rules={[{ required: true }]}><Input /></Form.Item>
          <Form.Item name="ear_tag" label="耳标"><Input /></Form.Item>
          <Form.Item name="strain_name" label="品系"><Input placeholder="C57BL/6" /></Form.Item>
          <Form.Item name="genotype" label="基因型"><Select options={['WT', 'HET', 'KO', 'HOM'].map((g) => ({ label: g, value: g }))} /></Form.Item>
          <Form.Item name="sex" label="性别"><Select options={[{ label: 'M', value: 'M' }, { label: 'F', value: 'F' }]} /></Form.Item>
          <Form.Item name="cage_id" label="笼位"><Input /></Form.Item>
          <Form.Item name="birth_date" label="出生日期"><DatePicker /></Form.Item>
          <Form.Item name="wean_date" label="离乳日期"><DatePicker /></Form.Item>
          <Form.Item name="sire_id" label="父鼠">
            <Select allowClear showSearch optionFilterProp="label" options={mice.filter(mouse => mouse.sex === 'M' && mouse.id !== editingMouse?.id).map(mouse => ({ value: mouse.id, label: mouse.mouse_id }))} />
          </Form.Item>
          <Form.Item name="dam_id" label="母鼠">
            <Select allowClear showSearch optionFilterProp="label" options={mice.filter(mouse => mouse.sex === 'F' && mouse.id !== editingMouse?.id).map(mouse => ({ value: mouse.id, label: mouse.mouse_id }))} />
          </Form.Item>
          <Form.Item name="status" label="状态"><Select options={Object.entries(STATUS_MAP).map(([value, item]) => ({ value, label: item.label }))} /></Form.Item>
        </Form>
      </Modal>

      <Drawer title={`小鼠档案 — ${detailMouse?.mouse_id}`} open={!!detailMouse} onClose={() => setDetailMouse(null)} width={860}>
        {detailMouse && (
          <div>
            <Row gutter={[16, 12]}>
              <GridCol span={12}><Text type="secondary">名称</Text><br /><Text strong>{detailMouse.mouse_id || '—'}</Text></GridCol>
              <GridCol span={12}><Text type="secondary">品系</Text><br /><Text strong>{detailMouse.strain_name || '—'}</Text></GridCol>
              <GridCol span={12}><Text type="secondary">基因型</Text><br /><Tag>{detailMouse.genotype || '—'}</Tag></GridCol>
              <GridCol span={12}><Text type="secondary">性别</Text><br /><Text strong>{detailMouse.sex || '—'}</Text></GridCol>
              <GridCol span={12}><Text type="secondary">笼位</Text><br /><Text strong>{detailMouse.cage_id || '—'}</Text></GridCol>
              <GridCol span={12}><Text type="secondary">状态</Text><br /><Tag color={STATUS_MAP[detailMouse.status]?.color}>{STATUS_MAP[detailMouse.status]?.label}</Tag></GridCol>
              <GridCol span={12}><Text type="secondary">出生日期</Text><br /><Text strong>{detailMouse.birth_date || '—'}</Text></GridCol>
              <GridCol span={12}><Text type="secondary">离乳日期</Text><br /><Text strong>{detailMouse.wean_date || '—'}</Text></GridCol>
            </Row>
            <Divider>生命周期</Divider>
            {detailMouse.life_events?.length ? (
              <Timeline items={detailMouse.life_events.map(event => ({
                children: <><Text strong>{event.event_type}</Text><br /><Text type="secondary">{event.event_date} · {event.detail || '无备注'}</Text></>,
              }))} />
            ) : <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无生命周期事件" />}
            <Button block icon={<HistoryOutlined />} onClick={() => setEventOpen(true)}>添加生命周期事件</Button>
            <Button block icon={<EditOutlined />} onClick={() => { const mouse = detailMouse; setDetailMouse(null); openEdit(mouse) }} style={{ marginTop: 8 }}>编辑完整信息</Button>
            <Divider>实验数据库</Divider>
            <Alert
              type="info"
              showIcon
              message="完整实验记录与实验内部阶段分开管理"
              description="三箱的三个阶段、Barnes 的训练日/轮次和测试阶段都属于一条完整实验记录。这里只处理多次完整实验如何进入统计。"
              style={{ marginBottom: 12 }}
            />
            <Space wrap style={{ marginBottom: 12 }}>
              <Text strong>实验类型</Text>
              <Select
                value={selectedParadigm}
                onChange={setSelectedParadigm}
                placeholder="选择实验类型"
                style={{ width: 190 }}
                options={databaseGroups.map(item => ({
                  value: item.paradigm,
                  label: `${item.paradigm} · ${item.record_count} 次完整实验`,
                }))}
              />
              <Button type="primary" icon={<PlusOutlined />} onClick={openExperimentCreate}>
                新建实验记录
              </Button>
            </Space>
            {activeDatabaseGroup && (
              <Card
                size="small"
                title="重复实验整理与统计纳入"
                style={{ marginBottom: 12 }}
                extra={(
                  <Tag color={activeDatabaseGroup.selection.status === 'ready' ? 'green' : 'orange'}>
                    {activeDatabaseGroup.selection.status === 'ready' ? '统计就绪' : activeDatabaseGroup.selection.status === 'stale' ? '结果已更新，需重新确认' : '待整理'}
                  </Tag>
                )}
              >
                <Space wrap style={{ marginBottom: 10 }}>
                  <Text>记录关系</Text>
                  {activeDatabaseGroup.paradigm === 'BARNES' ? (
                    <Tag color="purple">完整训练—测试协议</Tag>
                  ) : (
                    <Select
                      value={recordSemantics}
                      onChange={setRecordSemantics}
                      style={{ width: 150 }}
                      options={[
                        { value: 'replicate', label: '普通重复' },
                        { value: 'retest', label: '复测' },
                        { value: 'longitudinal', label: '纵向观察' },
                      ]}
                    />
                  )}
                  <Text>处理方式</Text>
                  <Select
                    value={curationMethod}
                    onChange={setCurationMethod}
                    style={{ width: 210 }}
                    options={[
                      { value: 'mean', label: '所选记录取平均值' },
                      { value: 'median', label: '所选记录取中位数' },
                      { value: 'trimmed_mean', label: '去除最高最低后平均' },
                      { value: 'latest', label: '使用最新一次' },
                      { value: 'specific', label: '使用指定一次' },
                      { value: 'manual_mean', label: '手动纳入后平均' },
                      { value: 'all_sessions', label: '保留全部场次/时间关系' },
                    ]}
                  />
                  <Button type="primary" loading={curationSaving} onClick={saveCuration}>
                    保存为统计结果
                  </Button>
                </Space>
                <Text type="secondary">
                  在下方记录表勾选要纳入的完整实验。原始记录和各次分析版本不会被修改或删除。
                </Text>
              </Card>
            )}
            <Table
              rowKey="id"
              size="small"
              loading={experimentLoading}
              dataSource={experimentRecords.filter(record => !selectedParadigm || record.paradigm === selectedParadigm)}
              locale={{ emptyText: '这只小鼠还没有实验记录' }}
              pagination={false}
              rowSelection={activeDatabaseGroup ? {
                selectedRowKeys: curatedRecordIds,
                getCheckboxProps: (record: MouseExperimentRecord) => ({ disabled: !record.has_result }),
                onChange: (keys: Key[]) => setCuratedRecordIds(keys.map(Number)),
                type: curationMethod === 'specific' ? 'radio' : 'checkbox',
              } : undefined}
            >
              <Table.Column title="类型" dataIndex="paradigm" width={80} render={(value: string) => <Tag color="cyan">{value}</Tag>} />
              <Table.Column title="实验" dataIndex="experiment_name" width={150} />
              <Table.Column title="重复" dataIndex="repeat_number" width={70} render={(value: number) => `第 ${value} 次`} />
              <Table.Column title="实验时间" dataIndex="performed_at" width={150} render={(value: string | null) => value ? dayjs(value).format('YYYY-MM-DD HH:mm') : '—'} />
              <Table.Column title="实验时年龄" dataIndex="age_weeks" width={100} render={(value: number | null) => value == null ? '—' : `${value} 周`} />
              <Table.Column title="视频/结果" width={100} render={(_: unknown, record: MouseExperimentRecord) => (
                <Space size={4}>
                  <Tag color={record.has_video ? 'blue' : 'default'}>视频</Tag>
                  <Tag color={record.has_result ? 'green' : 'default'}>结果</Tag>
                </Space>
              )} />
              <Table.Column title="操作" width={180} render={(_: unknown, record: MouseExperimentRecord) => (
                <Space size={4}>
                  <Button
                    type="link"
                    size="small"
                    onClick={() => navigate(
                      `/workspace/${record.experiment_id}?record_id=${record.id}`,
                    )}
                  >
                    追踪分析
                  </Button>
                  <Button type="link" size="small" onClick={() => openExperimentEdit(record)}>编辑</Button>
                  <Popconfirm
                    title="删除这条实验记录？"
                    description="该鼠在本次实验中的视频分配和分析结果也会删除。"
                    onConfirm={() => handleExperimentDelete(record)}
                  >
                    <Button type="link" danger size="small">删除</Button>
                  </Popconfirm>
                </Space>
              )} />
            </Table>
            {activeDatabaseGroup && activeDatabaseGroup.consistency.length > 0 && (
              <Card size="small" title="多次完整实验一致性" style={{ marginTop: 12 }}>
                <Table
                  rowKey="metric_key"
                  size="small"
                  dataSource={activeDatabaseGroup.consistency}
                  pagination={{ pageSize: 8 }}
                >
                  <Table.Column title="指标" dataIndex="metric_key" />
                  <Table.Column title="次数" dataIndex="count" width={65} />
                  <Table.Column title="均值" dataIndex="mean" width={100} render={(value: number) => value.toFixed(3)} />
                  <Table.Column title="中位数" dataIndex="median" width={100} render={(value: number) => value.toFixed(3)} />
                  <Table.Column title="范围" width={150} render={(_: unknown, row: ExperimentDatabaseGroup['consistency'][number]) => `${row.minimum.toFixed(3)} – ${row.maximum.toFixed(3)}`} />
                  <Table.Column title="CV" dataIndex="cv_percent" width={90} render={(value: number | null) => value == null ? '不适用' : `${value.toFixed(1)}%`} />
                  <Table.Column title="首末变化" dataIndex="change" width={100} render={(value: number) => value.toFixed(3)} />
                </Table>
              </Card>
            )}
          </div>
        )}
      </Drawer>

      <Modal
        title={editingExperiment ? '编辑实验记录' : '新建实验记录'}
        open={experimentOpen}
        onOk={handleExperimentSave}
        onCancel={() => { setExperimentOpen(false); setEditingExperiment(null) }}
      >
        <Form form={experimentForm} layout="vertical">
          <Form.Item
            name="experiment_name"
            label="实验名称"
            rules={[{ required: true, message: '请输入实验名称' }]}
            extra={editingExperiment && editingExperiment.batch_mouse_count > 1 ? '这是旧版共享记录；名称和范式保持只读，可新建独立记录后迁移数据' : undefined}
          >
            <Input
              disabled={!!editingExperiment && editingExperiment.batch_mouse_count > 1}
              placeholder={`${detailMouse?.mouse_id || 'Mouse'}_OF`}
            />
          </Form.Item>
          <Form.Item name="paradigm" label="实验类型" rules={[{ required: true }]}>
            <Select
              disabled={
                !!editingExperiment
                && (editingExperiment.batch_mouse_count > 1 || editingExperiment.has_result)
              }
              options={[
                { label: '旷场 (OF)', value: 'OF' },
                { label: '新物体识别 (NOR)', value: 'NOR' },
                { label: '十字高架 (EPM)', value: 'EPM' },
                { label: '三箱社交 (3CT)', value: '3CT' },
                { label: 'Barnes 迷宫', value: 'BARNES' },
              ]}
            />
          </Form.Item>
          <Form.Item name="performed_at" label="实验时间" rules={[{ required: true, message: '请选择实验时间' }]}>
            <DatePicker showTime style={{ width: '100%' }} />
          </Form.Item>
          <Form.Item name="repeat_number" label="同类实验重复序号" extra="留空时按该鼠和实验类型自动编号">
            <InputNumber min={1} precision={0} style={{ width: '100%' }} placeholder="自动编号" />
          </Form.Item>
          <Form.Item name="status" label="状态">
            <Select options={[
              { label: '待处理', value: 'pending' },
              { label: '已导入视频', value: 'imported' },
              { label: '已追踪', value: 'tracked' },
              { label: '已分析', value: 'analyzed' },
              { label: '已完成', value: 'completed' },
            ]} />
          </Form.Item>
          <Form.Item name="notes" label="备注"><Input.TextArea rows={3} /></Form.Item>
        </Form>
      </Modal>

      <Modal title="记录生命周期事件" open={eventOpen} onOk={handleLifeEvent} onCancel={() => setEventOpen(false)}>
        <Space direction="vertical" style={{ width: '100%' }}>
          <Select
            value={eventType}
            onChange={setEventType}
            style={{ width: '100%' }}
            options={['出生', '离乳', '基因鉴定', '换笼', '配种', '进入实验', '结束实验', '处死', '死亡'].map(value => ({ value, label: value }))}
          />
          <DatePicker value={eventDate} onChange={value => value && setEventDate(value)} style={{ width: '100%' }} />
          <Input.TextArea value={eventDetail} onChange={(event: ChangeEvent<HTMLTextAreaElement>) => setEventDetail(event.target.value)} placeholder="备注（可选）" />
        </Space>
      </Modal>
    </div>
  )
}
