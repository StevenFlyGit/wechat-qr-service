import { lazy, Suspense, useState } from 'react'
import { App as AntApp, Button, ConfigProvider, Form, Input, Modal } from 'antd'
import zhCN from 'antd/locale/zh_CN'
import { ApiOutlined, KeyOutlined, QrcodeOutlined } from '@ant-design/icons'
import { Link, NavLink, Outlet, Route, Routes } from 'react-router'
import { api, errorMessage } from './api'
const ContainerList = lazy(async () => ({ default: (await import('./pages/ContainerList')).ContainerList }))
const ContainerDetail = lazy(async () => ({ default: (await import('./pages/ContainerDetail')).ContainerDetail }))
const TAB_KEY = 'wechat-qr.management-api-key'

function readTabKey() {
  try {
    return sessionStorage.getItem(TAB_KEY) ?? ''
  } catch {
    return ''
  }
}

function storeTabKey(key: string) {
  try {
    if (key) sessionStorage.setItem(TAB_KEY, key)
    else sessionStorage.removeItem(TAB_KEY)
    return true
  } catch {
    return false
  }
}

function AdminLayout() {
  const [apiKey, setApiKey] = useState(readTabKey)
  const [keyDialog, setKeyDialog] = useState(false)
  const [busy, setBusy] = useState(false)
  const [form] = Form.useForm<{ key: string }>()
  const { message } = AntApp.useApp()

  async function verify({ key }: { key: string }) {
    if (busy) return
    setBusy(true)
    try {
      const candidate = key.trim()
      await api.list(candidate, 1)
      const retained = storeTabKey(candidate)
      setApiKey(candidate)
      closeKeyCheck()
      if (retained) message.success('API Key 校验通过')
      else message.warning('API Key 校验通过。浏览器限制了会话存储，刷新后需重新校验。')
    } catch (error) {
      form.setFields([{ name: 'key', errors: [await errorMessage(error)] }])
    } finally {
      setBusy(false)
    }
  }

  function closeKeyCheck() {
    form.resetFields()
    setKeyDialog(false)
  }

  function openKeyCheck() {
    setKeyDialog(true)
  }

  function clearKey() {
    const cleared = storeTabKey('')
    setApiKey('')
    closeKeyCheck()
    if (cleared) message.success('已清除当前标签页的 API Key')
    else message.warning('已退出管理。浏览器限制了会话存储，无法确认已清除保存的密钥。')
  }

  return (
    <div className="admin-shell">
      <header className="topbar">
        <Link className="brand" to="/admin">
          <span className="brand-mark"><QrcodeOutlined /></span>
          <span>微信群活码</span>
        </Link>
        <Button icon={<KeyOutlined />} disabled={!apiKey || busy} onClick={clearKey}>清除 API Key</Button>
      </header>
      <aside className="sidebar">
        <nav aria-label="主导航">
          <NavLink className="nav-link" to="/admin"><QrcodeOutlined />活码管理</NavLink>
        </nav>
        <a className="nav-link api-doc-link" href={`${import.meta.env.BASE_URL}docs`} target="_blank" rel="noreferrer">
          <ApiOutlined />API 文档
        </a>
      </aside>
      <main className="admin-content">
        <Suspense fallback={<div className="loading-state" role="status">正在加载</div>}>
          <Outlet context={{ apiKey, openKeyCheck }} />
        </Suspense>
      </main>
      <Modal
        title="校验管理 API Key" open={keyDialog} onOk={() => form.submit()}
        onCancel={() => { if (!busy) closeKeyCheck() }} confirmLoading={busy}
        okText="校验" cancelText="取消"
      >
        <p className="muted">请输入服务端设置的密钥。校验成功后，刷新当前标签页无需重新输入。</p>
        <Form form={form} layout="vertical" onFinish={verify} disabled={busy}>
          <Form.Item name="key" label="管理 API Key" rules={[{ required: true, whitespace: true, message: '请输入管理 API Key' }]}>
            <Input.Password autoComplete="off" placeholder="输入 MANAGEMENT_API_KEY" />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  )
}

export default function AdminApp() {
  return (
    <ConfigProvider locale={zhCN} button={{ autoInsertSpace: false }} theme={{
      token: {
        colorPrimary: '#1b57ca', colorText: '#172640', colorBorder: '#dae2ed',
        colorTextSecondary: '#53647b', borderRadius: 8, fontFamily: 'inherit',
      },
      components: { Button: { controlHeight: 36 }, Message: { contentBg: '#fff' } },
    }}>
      <AntApp message={{ maxCount: 2 }}>
        <Routes>
          <Route element={<AdminLayout />}>
            <Route index element={<ContainerList />} />
            <Route path="containers/:id" element={<ContainerDetail />} />
          </Route>
        </Routes>
      </AntApp>
    </ConfigProvider>
  )
}
