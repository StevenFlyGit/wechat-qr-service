import { useCallback, useEffect, useRef, useState } from 'react'
import { Alert, App, Button, Input } from 'antd'
import { ArrowLeftOutlined, DownloadOutlined, EditOutlined, ExportOutlined, LinkOutlined, UploadOutlined } from '@ant-design/icons'
import { Link, useLocation, useParams } from 'react-router'
import { useAdmin } from '../admin-context'
import { api, errorMessage } from '../api'
import { ContainerForm, displayDate, KeyRequired, LoadError, Loading, QrImage, QrPlaceholder, StatusLabel, useEntryActions } from '../components/admin'
import { useRemote } from '../remote'
import type { Container } from '../types'

function UploadGroupImage({ item, apiKey, onSaved }: {
  item: Container
  apiKey: string
  onSaved: (saved: Container) => void
}) {
  const input = useRef<HTMLInputElement>(null)
  const [file, setFile] = useState<File>()
  const [preview, setPreview] = useState<{ file: File; url: string }>()
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const { message } = App.useApp()

  useEffect(() => {
    if (!file) return
    const url = URL.createObjectURL(file)
    setPreview({ file, url })
    return () => URL.revokeObjectURL(url)
  }, [file])

  function select(selected?: File) {
    setError('')
    if (!selected) return
    if (!selected.size || selected.size > 5 * 1024 * 1024) {
      setError('请选择大小在 1 字节至 5 MiB 之间的图片。')
      return
    }
    setFile(selected)
  }

  async function save() {
    if (!file || busy) return
    setBusy(true)
    setError('')
    try {
      const saved = await api.upload(apiKey, item.id, file)
      message.success(item.has_qr_image ? '群二维码已替换' : '群二维码已上传')
      setFile(undefined)
      onSaved(saved)
    } catch (failure) {
      setError(await errorMessage(failure))
    } finally {
      setBusy(false)
    }
  }

  return <>
    {!file && <div className="upload-controls">
      <Button type={item.has_qr_image ? 'default' : 'primary'} icon={<UploadOutlined />}
        onClick={() => input.current?.click()}>
        {item.has_qr_image ? '替换群二维码' : '上传群二维码'}
      </Button>
      {!item.has_qr_image && <p className="muted">选择从微信保存的群二维码图片。</p>}
    </div>}
    {error && <Alert className="upload-error" showIcon type="error" title={error} />}
    <div className="qr-stage">
      {item.current_qr_image_url
        ? <QrImage path={item.current_qr_image_url} version={item.qr_updated_at} apiKey={apiKey} label="当前微信群二维码" />
        : <QrPlaceholder text="尚未上传群二维码" />}
    </div>
    <p className="muted qr-caption">{item.qr_updated_at ? `更新于 ${displayDate(item.qr_updated_at)}` : 'PNG、JPEG 或 WEBP，最大 5 MiB'}</p>
    <input
      ref={input} type="file" aria-label="选择微信群二维码" accept="image/png,image/jpeg,image/webp" hidden
      onChange={event => { select(event.target.files?.[0]); event.target.value = '' }}
    />
    {file && <div className="upload-preview">
      <div className="preview-info">
        {preview?.file === file && <img src={preview.url} alt="待上传图片预览" />}
        <div><strong>待上传图片</strong><span title={file.name}>{file.name}</span></div>
      </div>
      <div className="button-row">
        <Button type="primary" loading={busy} onClick={() => void save()}>{item.has_qr_image ? '确认替换' : '确认上传'}</Button>
        <Button disabled={busy} onClick={() => { setFile(undefined); setError('') }}>取消</Button>
      </div>
    </div>}
  </>
}

function DetailBody({ original, apiKey }: { original: Container; apiKey: string }) {
  const [item, setItem] = useState(original)
  const [editing, setEditing] = useState(false)
  const [switching, setSwitching] = useState(false)
  const [downloading, setDownloading] = useState(false)
  const groupPanel = useRef<HTMLElement>(null)
  const { hash } = useLocation()
  const { message } = App.useApp()
  const entry = useEntryActions(apiKey)

  useEffect(() => {
    const panel = groupPanel.current
    if (panel && hash === `#${panel.id}`) {
      panel.scrollIntoView({ block: 'start' })
      panel.focus({ preventScroll: true })
    }
  }, [hash])

  function applyMetadata(saved: Container) {
    setItem(current => ({ ...current, name: saved.name, title: saved.title, description: saved.description,
      status: saved.status, updated_at: [current.updated_at, saved.updated_at].sort()[1] }))
  }

  async function switchStatus() {
    if (switching) return
    const status = item.status === 'active' ? 'disabled' : 'active'
    setSwitching(true)
    try {
      applyMetadata(await api.update(apiKey, item.id, { status }))
      message.success(status === 'active' ? '容器已启用' : '容器已停用')
    } catch (error) {
      message.error(await errorMessage(error))
    } finally {
      setSwitching(false)
    }
  }

  async function download() {
    if (downloading) return
    setDownloading(true)
    try {
      await entry.download(item)
    } catch (error) {
      message.error(await errorMessage(error))
    } finally {
      setDownloading(false)
    }
  }

  return <>
    <header className="page-heading detail-heading">
      <div><h1>{item.name}</h1><p>管理群二维码和此容器的固定入口。</p></div>
      <StatusLabel status={item.status} />
    </header>
    <div className="detail-grid">
      <section className="panel detail-panel">
        <div className="panel-heading"><h2>基本信息</h2>
          <Button type="text" aria-label="编辑基本信息" icon={<EditOutlined />}
            onClick={() => setEditing(true)} disabled={switching}>编辑</Button>
        </div>
        <div className="panel-inset">
          <dl className="fields">
            <dt>容器名称</dt><dd>{item.name}</dd>
            <dt>展示标题</dt><dd>{item.title}</dd>
            <dt>展示简介</dt><dd>{item.description || '—'}</dd>
            <dt>创建时间</dt><dd>{displayDate(item.created_at)}</dd>
            <dt>最后修改</dt><dd>{displayDate(item.updated_at)}</dd>
          </dl>
          <Button loading={switching} onClick={() => void switchStatus()}>
            {item.status === 'active' ? '停用容器' : '启用容器'}
          </Button>
        </div>
      </section>
      <section className="panel detail-panel entry-panel">
        <div className="panel-heading"><h2>固定入口</h2></div>
        <div className="panel-inset">
          <div className="qr-stage"><QrImage path={item.entry_qr_url} apiKey={apiKey} label="固定入口二维码" /></div>
          <p className="muted qr-caption">适用于分享或打印，换群码后入口保持不变。</p>
          <Input aria-label="固定访问链接" readOnly value={item.public_url} onFocus={event => event.target.select()} />
          <div className="button-row entry-actions">
            <Button icon={<LinkOutlined />} onClick={() => void entry.copy(item)}>复制链接</Button>
            <Button icon={<DownloadOutlined />} loading={downloading} onClick={() => void download()}>下载 PNG</Button>
            <Button icon={<ExportOutlined />} href={item.public_url} target="_blank" rel="noreferrer">打开 H5</Button>
          </div>
        </div>
      </section>
      <section id="group-qr" ref={groupPanel} tabIndex={-1} aria-labelledby="group-qr-heading"
        className="panel detail-panel group-panel">
        <div className="panel-heading"><h2 id="group-qr-heading">当前微信群二维码</h2></div>
        <div className="panel-inset"><UploadGroupImage item={item} apiKey={apiKey} onSaved={saved => {
          setItem(current => ({ ...current, has_qr_image: saved.has_qr_image, qr_updated_at: saved.qr_updated_at,
            current_qr_image_url: saved.current_qr_image_url,
            updated_at: [current.updated_at, saved.updated_at].sort()[1] }))
        }} /></div>
      </section>
    </div>
    {editing && <ContainerForm item={item} onClose={() => setEditing(false)} onSave={async values => {
      applyMetadata(await api.update(apiKey, item.id, values))
      message.success('基本信息已保存')
    }} />}
  </>
}

export function ContainerDetail() {
  const { id = '' } = useParams()
  const { apiKey } = useAdmin()
  const load = useCallback((signal: AbortSignal) => api.detail(apiKey, id, signal), [apiKey, id])
  const detail = useRemote(load, Boolean(apiKey))
  return <>
    <Link to="/admin" className="back-link"><ArrowLeftOutlined />返回活码管理</Link>
    {!apiKey && <section className="panel"><KeyRequired /></section>}
    {detail.loading && <section className="panel"><Loading label="正在加载容器" /></section>}
    {detail.error && <section className="panel panel-inset">
      {detail.status === 404 ? <Alert type="warning" showIcon title="该容器不存在或已删除" />
        : <LoadError error={detail.error} status={detail.status} retry={detail.reload} />}
    </section>}
    {detail.data && <DetailBody key={detail.data.id} original={detail.data} apiKey={apiKey} />}
  </>
}
