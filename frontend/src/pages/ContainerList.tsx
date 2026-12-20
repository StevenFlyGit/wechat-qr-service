import { useCallback, useState } from 'react'
import { App, Button, Dropdown, Pagination, Tooltip } from 'antd'
import {
  DeleteOutlined, DownloadOutlined, ExportOutlined, LinkOutlined,
  MoreOutlined, PauseCircleOutlined, PlayCircleOutlined, PlusOutlined, QrcodeOutlined,
} from '@ant-design/icons'
import { Link } from 'react-router'
import { useAdmin } from '../admin-context'
import { api, errorMessage } from '../api'
import { ContainerForm, displayDate, KeyRequired, LoadError, Loading, StatusLabel, useEntryActions } from '../components/admin'
import { GroupImageUpload } from '../components/GroupImageUpload'
import { useRemote } from '../remote'
import type { Container } from '../types'

export function ContainerList() {
  const { apiKey } = useAdmin()
  const { message, modal } = App.useApp()
  const [page, setPage] = useState(1)
  const [createOpen, setCreateOpen] = useState(false)
  const [pending, setPending] = useState<number>()
  const entry = useEntryActions(apiKey)
  const load = useCallback((signal: AbortSignal) => api.list(apiKey, page, signal), [apiKey, page])
  const list = useRemote(load, Boolean(apiKey))

  async function perform(item: Container, operation: () => Promise<void>) {
    if (pending !== undefined) return
    setPending(item.id)
    try {
      await operation()
    } catch (error) {
      message.error(await errorMessage(error))
    } finally {
      setPending(undefined)
    }
  }

  function confirmDelete(item: Container) {
    modal.confirm({
      title: '删除活码容器',
      content: <p>确定删除「{item.name}」？删除后固定入口和群二维码将无法访问，此操作不可恢复。</p>,
      okText: '删除容器',
      okButtonProps: { danger: true },
      cancelText: '取消',
      onOk: () => perform(item, async () => {
        await api.remove(apiKey, item.id)
        message.success('容器已删除')
        if (page > 1 && list.data?.items.length === 1) setPage(page - 1)
        else list.reload()
      }),
    })
  }

  return <>
    <header className="page-heading">
      <div>
        <h1>活码管理</h1>
        <p>为微信群创建固定入口，随时替换群二维码。</p>
      </div>
      <Button type="primary" icon={<PlusOutlined />} disabled={!apiKey} onClick={() => setCreateOpen(true)}>
        新建容器
      </Button>
    </header>

    <section className="panel list-panel" aria-label="容器列表">
      <div className="panel-heading">
        <h2>活码容器</h2>
        {list.data && <span className="muted">共 {list.data.total} 个</span>}
      </div>
      {!apiKey && <KeyRequired />}
      {list.loading && <Loading label="正在加载容器" />}
      {list.error && <div className="panel-inset"><LoadError error={list.error} status={list.status} retry={list.reload} /></div>}
      {list.data && list.data.total === 0 && (
        <div className="empty-state">
          <span className="empty-icon"><QrcodeOutlined /></span>
          <h2>还没有活码容器</h2>
          <p>创建容器后，即可获得固定链接和入口二维码。</p>
          <Button onClick={() => setCreateOpen(true)}>新建容器</Button>
        </div>
      )}
      {list.data && list.data.total > 0 && <>
        <div className="list-grid list-labels" aria-hidden="true">
          <span>容器名称 / 展示标题</span><span>状态</span><span>群二维码</span><span>群码更新时间</span><span>操作</span>
        </div>
        <ul className="record-list">
          {list.data.items.map(item => <li className="list-grid record" key={item.id}>
            <div className="record-identity">
              <span className="record-mark"><QrcodeOutlined /></span>
              <div>
                <Link className="record-name" to={`containers/${item.id}`}>{item.name}</Link>
                <div className="record-title" title={item.title}>{item.title}</div>
              </div>
            </div>
            <StatusLabel status={item.status} />
            <div className="record-group">
              <span className={item.has_qr_image ? 'uploaded' : 'muted'}>
                {item.has_qr_image ? '已上传' : '未上传'}
              </span>
              <GroupImageUpload item={item} apiKey={apiKey} inList onSaved={list.reload} />
            </div>
            <time className="record-date" dateTime={item.qr_updated_at ?? undefined}>{displayDate(item.qr_updated_at)}</time>
            <div className="row-actions">
              <Tooltip title="复制固定链接">
                <Button type="text" aria-label="复制固定链接" icon={<LinkOutlined />} onClick={() => void entry.copy(item)} />
              </Tooltip>
              <Tooltip title="下载入口 PNG">
                <Button type="text" aria-label="下载入口 PNG" icon={<DownloadOutlined />} disabled={pending !== undefined}
                  onClick={() => void perform(item, () => entry.download(item))} />
              </Tooltip>
              <Tooltip title="预览访客页">
                <Button type="text" aria-label="预览访客页" href={item.public_url} target="_blank"
                  rel="noreferrer" icon={<ExportOutlined />} />
              </Tooltip>
              <Dropdown menu={{ items: [
                {
                  key: 'status', icon: item.status === 'active' ? <PauseCircleOutlined /> : <PlayCircleOutlined />,
                  label: item.status === 'active' ? '停用容器' : '启用容器',
                  onClick: () => void perform(item, async () => {
                    const status = item.status === 'active' ? 'disabled' : 'active'
                    await api.update(apiKey, item.id, { status })
                    message.success(status === 'active' ? '容器已启用' : '容器已停用')
                    list.reload()
                  }),
                },
                { key: 'delete', label: '删除容器', icon: <DeleteOutlined />, danger: true, onClick: () => confirmDelete(item) },
              ] }} trigger={['click']}>
                <Button type="text" aria-label="更多操作" icon={<MoreOutlined />} disabled={pending !== undefined} />
              </Dropdown>
            </div>
          </li>)}
        </ul>
        <footer className="list-footer">
          <Pagination current={page} total={list.data.total} pageSize={list.data.page_size}
            showSizeChanger={false} onChange={setPage} />
        </footer>
      </>}
    </section>

    {createOpen && <ContainerForm onClose={() => setCreateOpen(false)} onSave={async values => {
      await api.create(apiKey, values)
      message.success('容器已创建')
      if (page === 1) list.reload()
      else setPage(1)
    }} />}
  </>
}
