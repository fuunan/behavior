import { useEffect, useState, type ComponentType } from 'react'
import { useNavigate } from 'react-router-dom'
import { Card, Button, Modal, Input, Table, Space, Popconfirm, message, Row, Col, Statistic } from 'antd'
import { PlusOutlined, ExperimentOutlined, TeamOutlined, FolderOutlined } from '@ant-design/icons'
import { listProjects, createProject, deleteProject, Project } from '../api/projects'

const GridCol = Col as ComponentType<any>

export default function DashboardPage() {
  const [projects, setProjects] = useState<Project[]>([])
  const [loading, setLoading] = useState(false)
  const [createOpen, setCreateOpen] = useState(false)
  const [newName, setNewName] = useState('')
  const [newDesc, setNewDesc] = useState('')
  const navigate = useNavigate()

  const load = async () => {
    setLoading(true)
    try { setProjects(await listProjects()) } catch { message.error('加载项目失败') }
    setLoading(false)
  }

  useEffect(() => { load() }, [])

  const handleCreate = async () => {
    if (!newName.trim()) return
    try {
      await createProject(newName, newDesc)
      message.success('项目创建成功')
      setCreateOpen(false)
      setNewName('')
      setNewDesc('')
      load()
    } catch { message.error('创建失败') }
  }

  const handleDelete = async (id: number) => {
    try { await deleteProject(id); message.success('已删除'); load() } catch { message.error('删除失败') }
  }

  const totalMice = projects.reduce((s, p) => s + p.mouse_count, 0)
  const totalExps = projects.reduce((s, p) => s + p.experiment_count, 0)

  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 24 }}>
        <h2>项目总览</h2>
        <Button type="primary" icon={<PlusOutlined />} onClick={() => setCreateOpen(true)}>新建项目</Button>
      </div>

      <Row gutter={16} style={{ marginBottom: 24 }}>
        <GridCol span={8}><Card><Statistic title="项目数" value={projects.length} prefix={<FolderOutlined />} /></Card></GridCol>
        <GridCol span={8}><Card><Statistic title="小鼠总数" value={totalMice} prefix={<TeamOutlined />} /></Card></GridCol>
        <GridCol span={8}><Card><Statistic title="实验记录数" value={totalExps} prefix={<ExperimentOutlined />} /></Card></GridCol>
      </Row>

      <Table dataSource={projects} rowKey="id" loading={loading} onRow={(r: Project) => ({ onClick: () => navigate(`/colony?project_id=${r.id}`), style: { cursor: 'pointer' } })}>
        <Table.Column title="项目名称" dataIndex="name" />
        <Table.Column title="小鼠数" dataIndex="mouse_count" width={100} />
        <Table.Column title="实验记录数" dataIndex="experiment_count" width={110} />
        <Table.Column title="创建时间" dataIndex="created_at" width={180} render={(v: string) => v?.slice(0, 10)} />
        <Table.Column title="操作" width={140} render={(_: any, r: Project) => (
          <Space>
            <Button type="link" size="small" onClick={(e) => { e.stopPropagation(); navigate(`/colony?project_id=${r.id}`) }}>小鼠管理</Button>
            <Popconfirm title="确认删除？" onConfirm={(e) => { e?.stopPropagation(); handleDelete(r.id) }} onCancel={(e) => e?.stopPropagation()}>
              <Button type="link" size="small" danger onClick={(e) => e.stopPropagation()}>删除</Button>
            </Popconfirm>
          </Space>
        )} />
      </Table>

      <Modal title="新建项目" open={createOpen} onOk={handleCreate} onCancel={() => setCreateOpen(false)}>
        <Input placeholder="项目名称" value={newName} onChange={(e) => setNewName(e.target.value)} style={{ marginBottom: 12 }} />
        <Input placeholder="描述（可选）" value={newDesc} onChange={(e) => setNewDesc(e.target.value)} />
      </Modal>
    </div>
  )
}
