import axios from 'axios'
import type { Container, ContainerPage, CreateContainer, PublicContainer, UpdateContainer } from './types'

const http = axios.create({ timeout: 15_000 })
const containers = '/api/v1/containers'
const credentials = (key: string, signal?: AbortSignal) => ({
  headers: { 'X-API-Key': key },
  signal,
})

export const api = {
  async list(key: string, page: number, signal?: AbortSignal) {
    const { data } = await http.get<ContainerPage>(containers, {
      ...credentials(key, signal), params: { page, page_size: 20 },
    })
    return data
  },
  async detail(key: string, id: string, signal?: AbortSignal) {
    return (await http.get<Container>(`${containers}/${id}`, credentials(key, signal))).data
  },
  async create(key: string, values: CreateContainer) {
    return (await http.post<Container>(containers, values, credentials(key))).data
  },
  async update(key: string, id: number, values: UpdateContainer) {
    return (await http.patch<Container>(`${containers}/${id}`, values, credentials(key))).data
  },
  async remove(key: string, id: number) {
    await http.delete(`${containers}/${id}`, credentials(key))
  },
  async upload(key: string, id: number, file: File) {
    const body = new FormData()
    body.append('file', file)
    return (await http.put<Container>(`${containers}/${id}/qr-image`, body, {
      ...credentials(key), timeout: 30_000,
    })).data
  },
  async image(key: string, url: string, signal?: AbortSignal) {
    if (!/^\/api\/v1\/containers\/\d+\/(qr-image|entry-qr)$/.test(url)) {
      throw new Error('图片地址无效')
    }
    return (await http.get<Blob>(url, { ...credentials(key, signal), responseType: 'blob' })).data
  },
  async publicDetail(code: string, signal?: AbortSignal) {
    return (await http.get<PublicContainer>(
      `/api/v1/public/containers/${encodeURIComponent(code)}`, { signal },
    )).data
  },
}

export function statusCode(error: unknown) {
  return axios.isAxiosError(error) ? error.response?.status : undefined
}

export async function errorMessage(error: unknown) {
  if (statusCode(error) === 401) return '管理 API Key 缺失或无效，请重新校验。'
  if (!axios.isAxiosError(error)) return '操作失败，请稍后重试。'
  try {
    const response = error.response?.data
    const payload = response instanceof Blob ? JSON.parse(await response.text()) : response
    const detail = payload?.error
    if (detail?.fields?.length) return `${detail.message}，${detail.fields[0].message}`
    if (typeof detail?.message === 'string') return detail.message
  } catch {
    return '服务暂时不可用，请稍后重试。'
  }
  return '请求未完成，请检查网络并重试。'
}
