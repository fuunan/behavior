import { useEffect, useState } from 'react'
import { Outlet, useNavigate, useLocation } from 'react-router-dom'
import { Layout, Menu, Button, Tag, theme } from 'antd'
import {
  DashboardOutlined, TeamOutlined,
  MenuFoldOutlined, MenuUnfoldOutlined, BarChartOutlined,
  VideoCameraOutlined, RocketOutlined,
} from '@ant-design/icons'

const { Sider, Header, Content } = Layout

const menuItems = [
  { key: '/', icon: <DashboardOutlined />, label: '仪表盘' },
  { key: '/colony', icon: <TeamOutlined />, label: '小鼠管理' },
  { key: '/preprocessing', icon: <VideoCameraOutlined />, label: '视频预处理' },
  { key: '/batch', icon: <RocketOutlined />, label: '批量分析' },
  { key: '/plotting', icon: <BarChartOutlined />, label: '统计分析与绘图' },
]

function moduleKey(pathname: string) {
  if (
    pathname.startsWith('/colony')
    || pathname.startsWith('/workspace/')
    || pathname.startsWith('/analysis/')
    || pathname.startsWith('/barnes/')
  ) return '/colony'
  if (pathname.startsWith('/preprocessing')) return '/preprocessing'
  if (pathname.startsWith('/batch')) return '/batch'
  if (pathname.startsWith('/plotting')) return '/plotting'
  return '/'
}

export default function AppLayout() {
  const [collapsed, setCollapsed] = useState(false)
  const navigate = useNavigate()
  const location = useLocation()
  const { token: themeToken } = theme.useToken()

  useEffect(() => {
    const key = moduleKey(location.pathname)
    if (key !== '/') {
      sessionStorage.setItem(`behaviorapp:last-route:${key}`, (
        `${location.pathname}${location.search}${location.hash}`
      ))
    }
  }, [location.pathname, location.search, location.hash])

  return (
    <Layout style={{ minHeight: '100vh' }}>
      <Sider trigger={null} collapsible collapsed={collapsed} style={{ background: themeToken.colorBgContainer }}>
        <div style={{ height: 64, display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 8, fontSize: collapsed ? 16 : 18, fontWeight: 700, color: themeToken.colorPrimary, overflow: 'hidden' }}>
          <img
            src="/behaviorapp-logo.png"
            alt="MouseTrack"
            style={{ width: 38, height: 38, objectFit: 'contain', flex: '0 0 auto' }}
          />
          {!collapsed && <span>MouseTrack</span>}
        </div>
        <Menu
          mode="inline"
          selectedKeys={[moduleKey(location.pathname)]}
          items={menuItems}
          onClick={({ key }) => {
            const remembered = key === '/'
              ? '/'
              : sessionStorage.getItem(`behaviorapp:last-route:${key}`) || key
            navigate(remembered)
          }}
        />
      </Sider>
      <Layout>
        <Header style={{ background: themeToken.colorBgContainer, padding: '0 24px', display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
          <Button type="text" icon={collapsed ? <MenuUnfoldOutlined /> : <MenuFoldOutlined />} onClick={() => setCollapsed(!collapsed)} />
          <Tag color="cyan">本机运行 · 数据不上传</Tag>
        </Header>
        <Content style={{ margin: 16, padding: 24, background: themeToken.colorBgContainer, borderRadius: 8, minHeight: 280 }}>
          <Outlet />
        </Content>
      </Layout>
    </Layout>
  )
}
