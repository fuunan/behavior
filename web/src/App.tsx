import { useEffect, useState } from 'react'
import {
  Routes, Route, Navigate, useLocation, type Location,
} from 'react-router-dom'
import LoginPage from './pages/LoginPage'
import RegisterPage from './pages/RegisterPage'
import DashboardPage from './pages/DashboardPage'
import ColonyPage from './pages/ColonyPage'
import AnalysisPage from './pages/AnalysisPage'
import BarnesWorkflowPage from './pages/BarnesWorkflowPage'
import ExperimentWorkspacePage from './pages/ExperimentWorkspacePage'
import PlottingHubPage from './pages/PlottingHubPage'
import PlottingStudioPage from './pages/PlottingStudioPage'
import PreprocessingPage from './pages/PreprocessingPage'
import BatchAnalysisPage from './pages/BatchAnalysisPage'
import AppLayout from './components/Layout/AppLayout'

type ModuleKey = 'dashboard' | 'colony' | 'preprocessing' | 'plotting' | 'batch'

function moduleKey(pathname: string): ModuleKey {
  if (
    pathname.startsWith('/colony')
    || pathname.startsWith('/workspace/')
    || pathname.startsWith('/analysis/')
    || pathname.startsWith('/barnes/')
    || pathname.startsWith('/experiments')
  ) return 'colony'
  if (pathname.startsWith('/preprocessing')) return 'preprocessing'
  if (pathname.startsWith('/plotting')) return 'plotting'
  if (pathname.startsWith('/batch')) return 'batch'
  return 'dashboard'
}

function ModuleRoutes({ module, location }: { module: ModuleKey; location: Location }) {
  if (module === 'dashboard') {
    return <DashboardPage />
  }
  if (module === 'colony') {
    return (
      <Routes location={location}>
        <Route path="colony" element={<ColonyPage />} />
        <Route path="experiments" element={<Navigate to="/colony" replace />} />
        <Route path="analysis/:experimentId" element={<AnalysisPage />} />
        <Route path="barnes/:experimentId" element={<BarnesWorkflowPage />} />
        <Route path="workspace/:experimentId" element={<ExperimentWorkspacePage />} />
      </Routes>
    )
  }
  if (module === 'preprocessing') {
    return (
      <Routes location={location}>
        <Route path="preprocessing" element={<PreprocessingPage />} />
      </Routes>
    )
  }
  if (module === 'batch') {
    return (
      <Routes location={location}>
        <Route path="batch" element={<BatchAnalysisPage />} />
      </Routes>
    )
  }
  return (
    <Routes location={location}>
      <Route path="plotting" element={<PlottingHubPage />} />
      <Route path="plotting/experiment/:experimentId" element={<PlottingStudioPage />} />
      <Route path="plotting/dataset/:datasetId" element={<PlottingStudioPage />} />
    </Routes>
  )
}

function PersistentModuleRoutes() {
  const location = useLocation()
  const activeModule = moduleKey(location.pathname)
  const [locations, setLocations] = useState<Partial<Record<ModuleKey, Location>>>({
    [activeModule]: location,
  })

  useEffect(() => {
    setLocations(current => ({ ...current, [activeModule]: location }))
  }, [activeModule, location])

  const renderedLocations = { ...locations, [activeModule]: location }
  return (
    <>
      {(Object.entries(renderedLocations) as Array<[ModuleKey, Location]>).map(
        ([module, cachedLocation]) => (
          <div
            key={module}
            aria-hidden={module !== activeModule}
            style={{ display: module === activeModule ? 'block' : 'none' }}
          >
            <ModuleRoutes module={module} location={cachedLocation} />
          </div>
        ),
      )}
    </>
  )
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/register" element={<RegisterPage />} />
      <Route path="/" element={<AppLayout />}>
        <Route index element={<PersistentModuleRoutes />} />
        <Route path="*" element={<PersistentModuleRoutes />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
