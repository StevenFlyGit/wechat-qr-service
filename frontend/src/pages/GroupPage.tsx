import { useCallback, useState } from 'react'
import { useParams } from 'react-router'
import { api } from '../api'
import { useRemote } from '../remote'

function GroupImage({ url, retry }: { url: string; retry: () => void }) {
  const [failed, setFailed] = useState(false)
  const [loaded, setLoaded] = useState(false)
  if (failed) return <div className="visitor-state" role="alert">
    <p>群二维码加载失败</p>
    <button onClick={retry}>重新加载</button>
  </div>
  return <>
    {!loaded && <div className="visitor-state" role="status"><p>正在加载群二维码</p></div>}
    <img className="visitor-image" src={url} alt="当前微信群二维码" onError={() => setFailed(true)}
      onLoad={() => setLoaded(true)} hidden={!loaded} />
    {loaded && <p className="visitor-hint">请在微信中长按识别二维码，加入群聊。</p>}
  </>
}

export function GroupPage() {
  const { code = '' } = useParams()
  const load = useCallback((signal: AbortSignal) => api.publicDetail(code, signal), [code])
  const group = useRemote(load)
  return <main className="visitor">
    <article className="visitor-panel">
      {group.loading && <div className="visitor-state" role="status"><p>正在加载</p></div>}
      {group.error && <div className="visitor-state" role="alert">
        <h1>{group.status === 404 ? '该活码不存在或已失效' : '页面加载失败'}</h1>
        {group.status !== 404 && <button onClick={group.reload}>重新加载</button>}
      </div>}
      {group.data && <>
        <h1>{group.data.title}</h1>
        {group.data.description && <p className="visitor-description">{group.data.description}</p>}
        {group.data.display_state === 'empty' && <div className="visitor-state visitor-notice">
          <p>群二维码暂未上传，请稍后再试</p>
        </div>}
        {group.data.display_state === 'disabled' && <div className="visitor-state visitor-notice">
          <p>该群暂不开放加入</p>
        </div>}
        {group.data.qr_image_url && <GroupImage key={group.data.qr_image_url} url={group.data.qr_image_url} retry={group.reload} />}
      </>}
    </article>
  </main>
}
