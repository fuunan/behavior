import { useState } from 'react'
import { useNavigate, Link } from 'react-router-dom'
import { Form, Input, Button, message } from 'antd'
import { MailOutlined, LockOutlined, UserOutlined, TeamOutlined } from '@ant-design/icons'
import { register } from '../api/auth'
import { useAuthStore } from '../stores/authStore'

export default function RegisterPage() {
  const [loading, setLoading] = useState(false)
  const navigate = useNavigate()
  const setAuth = useAuthStore((s) => s.setAuth)

  const onFinish = async (values: any) => {
    setLoading(true)
    try {
      const res = await register(values)
      setAuth(res.access_token, { id: res.user_id, email: res.email, display_name: res.display_name, role: res.role })
      message.success('注册成功')
      navigate('/')
    } catch {
      message.error('注册失败，可能邮箱已被注册')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="login-container">
      <div className="login-card">
        <div className="login-title">
          <h1>注册账户</h1>
          <p>创建您的实验室账户</p>
        </div>
        <Form layout="vertical" size="large" onFinish={onFinish}>
          <Form.Item name="email" rules={[{ required: true, message: '请输入邮箱' }]}>
            <Input prefix={<MailOutlined />} placeholder="邮箱" />
          </Form.Item>
          <Form.Item name="display_name" rules={[{ required: true, message: '请输入姓名' }]}>
            <Input prefix={<UserOutlined />} placeholder="姓名" />
          </Form.Item>
          <Form.Item name="organization_name" rules={[{ required: true, message: '请输入实验室名称' }]}>
            <Input prefix={<TeamOutlined />} placeholder="实验室名称" />
          </Form.Item>
          <Form.Item name="password" rules={[{ required: true, min: 6, message: '密码至少6位' }]}>
            <Input.Password prefix={<LockOutlined />} placeholder="密码" />
          </Form.Item>
          <Form.Item>
            <Button type="primary" htmlType="submit" loading={loading} block>
              注册
            </Button>
          </Form.Item>
        </Form>
        <div style={{ textAlign: 'center' }}>
          已有账户？ <Link to="/login">登录</Link>
        </div>
      </div>
    </div>
  )
}
