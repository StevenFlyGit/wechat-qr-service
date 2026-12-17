import { useOutletContext } from 'react-router'

interface AdminContext {
  apiKey: string
  openKeyCheck: () => void
}

export function useAdmin() {
  return useOutletContext<AdminContext>()
}
