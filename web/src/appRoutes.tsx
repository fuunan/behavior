import { useEffect, useState } from 'react'
import {
  Routes, Route, Navigate, useLocation, type Location,
} from 'react-router-dom'
import DashboardPage from './pages/DashboardPage'
import ColonyPage from './pages/ColonyPage'
import AnalysisPage from './pages/AnalysisPage'
import BarnesWorkflowPage from './pages/BarnesWorkflowPage'
import ExperimentWorkspacePage from './pages/ExperimentWorkspacePage'
import PlottingHubPage from './pages/PlottingHubPage'
import PlottingStudioPage from './pages/PlottingStudioPage'
import PreprocessingPage from './pages/PreprocessingPage'
import BatchAnalysisPage from './pages/BatchAnalysisPage'

export type ModuleKey = 'dashboard' | 'colony' | 'preprocessing' | 'plotting' | 'batch'

export function moduleKey(pathname: string): ModuleKey {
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
  // Module pages are intentionally cached so background analysis jobs keep
  // polling while the researcher visits another module. Pass the outer
  // router key to cached experiment workspaces so they can refresh durable
  // workflow state when the researcher returns.
  const refreshKey = useLocation().key
  if (module === 'dashboard') return <DashboardPage />
  if (module === 'colony') {
    return (
      <Routes location={location}>
        <Route path="colony" element={<ColonyPage />} />
        <Route path="experiments" element={<Navigate to="/colony" replace />} />
        <Route path="analysis/:experimentId" element={<AnalysisPage />} />
        <Route path="barnes/:experimentId" element={<BarnesWorkflowPage />} />
        <Route
          path="workspace/:experimentId"
          element={<ExperimentWorkspacePage refreshKey={refreshKey} />}
        />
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

export function PersistentModuleRoutes() {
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
