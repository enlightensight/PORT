import React from 'react'
import ReactDOM from 'react-dom/client'
import { BrowserRouter, Routes, Route } from 'react-router-dom'
import App from './App'
import DashboardPage from './pages/DashboardPage'
import ReplayPage from './pages/ReplayPage'
import AdminPage from './pages/AdminPage'
import MappingAdminPage from './pages/MappingAdminPage'
import JobTrackingPage from './pages/JobTrackingPage'
import './index.css'

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<App />}>
          <Route index element={<DashboardPage />} />
          <Route path="replay" element={<ReplayPage />} />
          <Route path="jobs" element={<JobTrackingPage />} />
          <Route path="admin" element={<AdminPage />} />
          <Route path="mapping-admin" element={<MappingAdminPage />} />
        </Route>
      </Routes>
    </BrowserRouter>
  </React.StrictMode>
)
