import { useEffect, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { Card, Table, Typography, Button, Space, message, Tag } from 'antd'
import { BarChartOutlined, DownloadOutlined } from '@ant-design/icons'
import { aggregateResults, downloadResults } from '../api/pipelines'
import { getExperiment } from '../api/experiments'

const { Title } = Typography

export default function AnalysisPage() {
  const navigate = useNavigate()
  const { experimentId } = useParams<{ experimentId: string }>()
  const id = parseInt(experimentId || '0')
  
  const [experiment, setExperiment] = useState<any>(null)
  const [data, setData] = useState<any[]>([])
  const [columns, setColumns] = useState<any[]>([])
  const [loading, setLoading] = useState(true)
  
  useEffect(() => {
    if (!id) return
    setLoading(true)
    
    getExperiment(id).then(exp => setExperiment(exp)).catch(() => {})
    
    aggregateResults([id], {})
      .then((res: any) => {
        const rows = res.data || []
        setData(rows)
        if (rows.length > 0) {
          const cols = Object.keys(rows[0])
            .filter(k => !k.startsWith('_'))
            .map(k => ({
              title: k,
              dataIndex: k,
              key: k,
              width: k === 'mouse_id' ? 150 : 120,
              render: (v: any) => typeof v === 'number' ? v.toFixed(2) : v,
            }))
          setColumns(cols)
        }
      })
      .catch(() => message.error('加载分析结果失败'))
      .finally(() => setLoading(false))
  }, [id])
  
  const handleExport = async (format: string) => {
    try {
      const blob = await downloadResults([id], format as 'wide' | 'tidy')
      const url = URL.createObjectURL(blob)
      const anchor = document.createElement('a')
      anchor.href = url
      anchor.download = `mousetrack-${experiment?.paradigm || 'results'}-${format}.csv`
      anchor.click()
      URL.revokeObjectURL(url)
      message.success('分析结果 CSV 已下载')
    } catch (error: any) {
      message.error(error?.response?.data?.detail || '导出失败')
    }
  }
  
  return (
    <div style={{ padding: 24 }}>
      <Title level={4}>
        分析结果
        {experiment && <Tag style={{ marginLeft: 12 }}>{experiment.paradigm}</Tag>}
        {experiment && <Tag>{experiment.name}</Tag>}
      </Title>
      
      <Card style={{ marginBottom: 16 }}>
        <Space>
          <Button icon={<DownloadOutlined />} onClick={() => handleExport('wide')}>导出 Wide</Button>
          <Button icon={<DownloadOutlined />} onClick={() => handleExport('tidy')}>导出 Tidy</Button>
          <Button
            type="primary"
            icon={<BarChartOutlined />}
            onClick={() => navigate(`/plotting/experiment/${id}`)}
          >
            生成推荐图
          </Button>
        </Space>
      </Card>
      
      <Card>
        <Table
          dataSource={data}
          columns={columns}
          rowKey="mouse_id"
          loading={loading}
          size="middle"
          scroll={{ x: 'max-content' }}
          pagination={{ pageSize: 20 }}
        />
      </Card>
    </div>
  )
}
