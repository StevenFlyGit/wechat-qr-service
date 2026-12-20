import { useEffect, useRef, useState, type ReactNode } from 'react'
import { Alert, App, Button, Modal } from 'antd'
import { UploadOutlined } from '@ant-design/icons'
import { api, errorMessage } from '../api'
import type { Container } from '../types'

export function GroupImageUpload({ item, apiKey, onSaved, inList = false, children }: {
  item: Container
  apiKey: string
  onSaved: (saved: Container) => void
  inList?: boolean
  children?: ReactNode
}) {
  const input = useRef<HTMLInputElement>(null)
  const [file, setFile] = useState<File>()
  const [preview, setPreview] = useState<{ file: File; url: string }>()
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const { message } = App.useApp()
  const action = item.has_qr_image ? '替换群二维码' : '上传群二维码'
  const confirm = item.has_qr_image ? '确认替换' : '确认上传'

  useEffect(() => {
    if (!file) return
    const url = URL.createObjectURL(file)
    setPreview({ file, url })
    return () => URL.revokeObjectURL(url)
  }, [file])

  function select(selected?: File) {
    if (!selected) return
    setError('')
    if (!selected.size || selected.size > 5 * 1024 * 1024) {
      const warning = '请选择大小在 1 字节至 5 MiB 之间的图片。'
      if (inList) message.error(warning)
      else setError(warning)
      return
    }
    setFile(selected)
  }

  function cancel() {
    if (busy) return
    setFile(undefined)
    setError('')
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

  const choose = () => input.current?.click()
  const failure = error && <Alert className="upload-error" showIcon type="error" title={error} />
  const selection = file && <div className="preview-info">
    {preview?.file === file && <img src={preview.url} alt="待上传图片预览" />}
    <div><strong>待上传图片</strong><span title={file.name}>{file.name}</span></div>
  </div>

  return <>
    <input
      ref={input} type="file" aria-label="选择微信群二维码" accept="image/png,image/jpeg,image/webp" hidden
      onChange={event => { select(event.target.files?.[0]); event.target.value = '' }}
    />
    {inList ? <>
      <Button className="record-upload" type="link" onClick={choose}>{action}</Button>
      {file && <Modal title={action} open confirmLoading={busy} okText={confirm}
        cancelText="取消" onOk={() => void save()} onCancel={cancel}>
        <p className="qr-caption">容器「{item.name}」</p>
        {selection}
        {failure}
      </Modal>}
    </> : <>
      {!file && <div className="upload-controls">
        <Button type={item.has_qr_image ? 'default' : 'primary'} icon={<UploadOutlined />} onClick={choose}>{action}</Button>
        {!item.has_qr_image && <p className="muted">选择从微信保存的群二维码图片。</p>}
      </div>}
      {failure}
      {children}
      {file && <div className="upload-preview">
        {selection}
        <div className="button-row">
          <Button type="primary" loading={busy} onClick={() => void save()}>{confirm}</Button>
          <Button disabled={busy} onClick={cancel}>取消</Button>
        </div>
      </div>}
    </>}
  </>
}
