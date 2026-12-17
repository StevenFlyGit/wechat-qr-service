import { useCallback, useEffect, useState } from 'react'
import { Alert, App, Button, Form, Input, Modal, Spin } from 'antd'
import { CheckCircleOutlined, KeyOutlined, PauseCircleOutlined, QrcodeOutlined } from '@ant-design/icons'
import { api, errorMessage } from '../api'
import { useAdmin } from '../admin-context'
import { useRemote } from '../remote'
import type { Container, CreateContainer, Status } from '../types'

const dateFormat = new Intl.DateTimeFormat('zh-CN', {
  year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hour12: false,
})

export function displayDate(value: string | null) {
  return value ? dateFormat.format(new Date(value)) : '—'
}

export function StatusLabel({ status }: { status: Status }) {
  return status === 'active'
    ? <span className="status-label enabled"><CheckCircleOutlined />已启用</span>
    : <span className="status-label paused"><PauseCircleOutlined />已停用</span>
}

export function Loading({ label = '正在加载' }: { label?: string }) {
  return <div className="loading-state" role="status"><Spin />{label}</div>
}

export function KeyRequired() {
  const { openKeyCheck } = useAdmin()
  return <div className="empty-state">
    <span className="empty-icon"><KeyOutlined /></span>
    <h2>校验管理 API Key</h2>
    <p>校验通过后即可查看和管理活码容器。</p>
    <Button type="primary" onClick={openKeyCheck}>校验密钥</Button>
  </div>
}

export function LoadError({ error, status, retry }: { error: string; status?: number; retry: () => void }) {
  const { openKeyCheck } = useAdmin()
  return <Alert type="error" showIcon title={error} action={status === 401
    ? <Button onClick={openKeyCheck}>重新校验</Button>
    : <Button onClick={retry}>重试</Button>} />
}

export function ContainerForm({ item, onSave, onClose }: {
  item?: Container
  onSave: (values: CreateContainer) => Promise<unknown>
  onClose: () => void
}) {
  const [form] = Form.useForm<CreateContainer>()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const title = item ? '编辑基本信息' : '新建容器'

  async function save(values: CreateContainer) {
    if (busy) return
    setBusy(true)
    setError('')
    try {
      const name = values.name.trim()
      const titleValue = values.title?.trim()
      await onSave({
        name, ...(titleValue ? { title: titleValue } : {}), description: values.description ?? '',
      })
      onClose()
    } catch (failure) {
      setError(await errorMessage(failure))
    } finally {
      setBusy(false)
    }
  }

  const length = (max: number, trim = false) => ({
    validator: (_: unknown, value: string | undefined) =>
      [...(trim ? value?.trim() ?? '' : value ?? '')].length <= max
        ? Promise.resolve() : Promise.reject(new Error(`最多输入 ${max} 个字符`)),
  })
  return <Modal
    open title={title} onCancel={() => { if (!busy) onClose() }} onOk={() => form.submit()}
    okText={item ? '保存修改' : '创建容器'} cancelText="取消" confirmLoading={busy}
  >
    <Form
      form={form} layout="vertical" disabled={busy} onFinish={save}
      initialValues={{ name: item?.name, title: item?.title, description: item?.description }}
    >
      {error && <Alert className="form-error" type="error" title={error} showIcon />}
      <Form.Item name="name" label="容器名称" rules={[
        { required: true, whitespace: true, message: '请输入容器名称' }, length(100, true),
      ]}>
        <Input placeholder="例如：机器人交流群" />
      </Form.Item>
      <Form.Item name="title" label="展示标题" rules={[
        ...(item ? [{ required: true, whitespace: true, message: '请输入展示标题' }] : []), length(100, true),
      ]}>
        <Input placeholder="留空时使用容器名称" />
      </Form.Item>
      <Form.Item name="description" label="展示简介" rules={[length(500)]}>
        <Input.TextArea rows={3} placeholder="可选，显示在访客页面" />
      </Form.Item>
      {!item && <p className="muted">创建后，在列表中点击「上传群二维码」，选择从微信保存的群二维码图片。</p>}
    </Form>
  </Modal>
}

export function useEntryActions(key: string) {
  const { message, modal } = App.useApp()

  async function copy(item: Container) {
    try {
      await navigator.clipboard.writeText(item.public_url)
      message.success('固定链接已复制')
    } catch {
      modal.info({
        title: '复制固定链接',
        content: <Input aria-label="固定链接" readOnly value={item.public_url} onFocus={event => event.target.select()} />,
        okText: '关闭',
      })
    }
  }

  async function download(item: Container) {
    const blob = await api.image(key, item.entry_qr_url)
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = `entry-qr-${item.code}.png`
    document.body.append(link)
    link.click()
    link.remove()
    window.setTimeout(() => URL.revokeObjectURL(url), 1_000)
    message.success('已开始下载入口二维码')
  }

  return { copy, download }
}

export function QrImage({ path, apiKey, label, version }: {
  path: string
  apiKey: string
  label: string
  version?: string | null
}) {
  const [image, setImage] = useState<{ blob: Blob; url: string }>()
  const load = useCallback((signal: AbortSignal) => api.image(apiKey, path, signal), [path, apiKey, version])
  const { data, error, loading, reload } = useRemote(load)
  useEffect(() => {
    if (!data) return
    const url = URL.createObjectURL(data)
    setImage({ blob: data, url })
    return () => URL.revokeObjectURL(url)
  }, [data])

  if (error) return <div className="qr-placeholder"><p>{error}</p><Button size="small" onClick={reload}>重试</Button></div>
  if (loading || !image || image.blob !== data) return <div className="qr-placeholder"><Spin /></div>
  return <img className="qr-image" src={image.url} alt={label} />
}

export function QrPlaceholder({ text }: { text: string }) {
  return <div className="qr-placeholder"><QrcodeOutlined /><span>{text}</span></div>
}
