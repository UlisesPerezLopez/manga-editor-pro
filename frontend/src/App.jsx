// App.jsx — Versión final Sprint 8
// Rutas completas con LandingPage pública y rutas protegidas.

import { BrowserRouter, Routes, Route, Navigate, useLocation } from 'react-router-dom'
import useAuthStore from './store/authStore'
import { ThemeProvider } from './context/ThemeContext'
import BackgroundSlideshow from './components/common/BackgroundSlideshow'
import ThemeTokenEditor from './components/common/ThemeTokenEditor'
import { ENABLE_THEME_EDITOR } from './config/features'
import LandingPage    from './pages/LandingPage'
import Login          from './pages/Login'
import Register       from './pages/Register'
import Dashboard      from './pages/Dashboard'
import NewProject     from './pages/NewProject'
import ProjectStudio  from './pages/ProjectStudio'
import Editor         from './pages/Editor'

const RUTAS_CON_FONDO = ['/', '/login', '/register', '/new-project', '/nuevo-proyecto']

function RutaPrivada({ children }) {
  const { token } = useAuthStore()
  return token ? children : <Navigate to="/login" replace />
}

function RutaPublica({ children }) {
  const { token } = useAuthStore()
  return !token ? children : <Navigate to="/dashboard" replace />
}

function AppContent() {
  const location = useLocation()
  const mostrarFondo = RUTAS_CON_FONDO.includes(location.pathname)

  return (
    <>
      {mostrarFondo && <BackgroundSlideshow />}
      <Routes>
        {/* Landing pública — ruta raíz */}
        <Route path="/" element={<LandingPage />} />

        {/* Rutas públicas (redirigen al dashboard si ya hay sesión) */}
        <Route path="/login"    element={<RutaPublica><Login /></RutaPublica>} />
        <Route path="/register" element={<RutaPublica><Register /></RutaPublica>} />

        {/* Rutas privadas */}
        <Route path="/dashboard" element={
          <RutaPrivada><Dashboard /></RutaPrivada>
        } />
        <Route path="/nuevo-proyecto" element={
          <RutaPrivada><NewProject /></RutaPrivada>
        } />
        <Route path="/new-project" element={
          <RutaPrivada><NewProject /></RutaPrivada>
        } />
        <Route path="/proyecto/:id" element={
          <RutaPrivada><ProjectStudio /></RutaPrivada>
        } />
        <Route path="/project/:id" element={
          <RutaPrivada><ProjectStudio /></RutaPrivada>
        } />
        <Route path="/editor/:id" element={
          <RutaPrivada><Editor /></RutaPrivada>
        } />

        {/* 404 → Landing */}
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
      {ENABLE_THEME_EDITOR && !location.pathname.startsWith('/editor') && <ThemeTokenEditor />}
    </>
  )
}

function App() {
  return (
    <ThemeProvider>
      <BrowserRouter>
        <AppContent />
      </BrowserRouter>
    </ThemeProvider>
  )
}

export default App