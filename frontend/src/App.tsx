import { lazy, Suspense } from 'react'
import { Navigate, Route, Routes } from 'react-router'
import { GroupPage } from './pages/GroupPage'

const AdminApp = lazy(() => import('./AdminApp'))

export function App() {
  return <Routes>
    <Route path="/" element={<Navigate to="/admin" replace />} />
    <Route path="/admin/*" element={<Suspense fallback={<div className="loading-state" role="status">正在加载管理端</div>}>
      <AdminApp />
    </Suspense>} />
    <Route path="/g/:code" element={<GroupPage />} />
  </Routes>
}
