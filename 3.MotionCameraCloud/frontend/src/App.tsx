import { Navigate, Route, Routes } from 'react-router'
import Layout from './components/Layout'
import RequireAdmin from './components/RequireAdmin'
import RequireAuth from './components/RequireAuth'
import AccountPage from './pages/AccountPage'
import DashboardPage from './pages/DashboardPage'
import LivePage from './pages/LivePage'
import LoginPage from './pages/LoginPage'
import PhotosPage from './pages/PhotosPage'
import UsersPage from './pages/UsersPage'
import VideosPage from './pages/VideosPage'

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />

      {/* Everything below requires a signed-in user */}
      <Route
        element={
          <RequireAuth>
            <Layout />
          </RequireAuth>
        }
      >
        <Route index element={<DashboardPage />} />
        <Route path="photos" element={<PhotosPage />} />
        <Route path="videos" element={<VideosPage />} />
        <Route path="live" element={<LivePage />} />
        <Route path="account" element={<AccountPage />} />
        <Route
          path="admin/users"
          element={
            <RequireAdmin>
              <UsersPage />
            </RequireAdmin>
          }
        />
      </Route>

      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
