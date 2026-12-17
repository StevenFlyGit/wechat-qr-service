export type Status = 'active' | 'disabled'

export interface Container {
  id: number
  code: string
  name: string
  title: string
  description: string
  status: Status
  has_qr_image: boolean
  qr_updated_at: string | null
  current_qr_image_url: string | null
  public_url: string
  entry_qr_url: string
  created_at: string
  updated_at: string
}

export interface ContainerPage {
  items: Container[]
  page: number
  page_size: number
  total: number
}

export interface PublicContainer {
  code: string
  title: string
  description: string
  status: Status
  display_state: 'available' | 'empty' | 'disabled'
  qr_image_url: string | null
  qr_updated_at: string | null
}

export interface CreateContainer {
  name: string
  title?: string
  description?: string
}

export type UpdateContainer = Partial<CreateContainer & { status: Status }>
