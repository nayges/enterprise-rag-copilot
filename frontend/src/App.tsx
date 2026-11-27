import { lazy, Suspense } from 'react'
import { Route, Routes } from 'react-router-dom'
import Layout from './Layout'
import AskPage from './pages/AskPage'
import DocumentsPage from './pages/DocumentsPage'
import AboutPage from './pages/AboutPage'
import { Spinner } from './ui'

const DashboardPage = lazy(() => import('./pages/DashboardPage'))
const EvaluationPage = lazy(() => import('./pages/EvaluationPage'))

export default function App() {
  return (
    <Suspense fallback={<Spinner />}>
      <Routes>
        <Route element={<Layout />}>
          <Route index element={<AskPage />} />
          <Route path="documents" element={<DocumentsPage />} />
          <Route path="dashboard" element={<DashboardPage />} />
          <Route path="evaluation" element={<EvaluationPage />} />
          <Route path="about" element={<AboutPage />} />
          <Route path="*" element={<p className="text-sm text-slate-600">Page not found.</p>} />
        </Route>
      </Routes>
    </Suspense>
  )
}
