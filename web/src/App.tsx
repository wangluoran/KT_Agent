import { Navigate, Route, Routes } from 'react-router-dom'
import { useAuth } from './auth'
import Login from './components/Login'
import Shell from './components/Shell'
import LessonPage from './pages/LessonPage'
import MinePage from './pages/MinePage'

export default function App() {
  const { token, booting } = useAuth()

  if (booting) {
    return (
      <div className="boot">
        <div className="boot-dot" />
        正在载入学习空间…
      </div>
    )
  }

  if (!token) return <Login />

  return (
    <Routes>
      <Route
        path="/mine"
        element={
          <Shell>
            <MinePage />
          </Shell>
        }
      />
      <Route
        path="/lesson/:id"
        element={
          <Shell>
            <LessonPage />
          </Shell>
        }
      />
      <Route path="*" element={<Navigate to="/mine" replace />} />
    </Routes>
  )
}
