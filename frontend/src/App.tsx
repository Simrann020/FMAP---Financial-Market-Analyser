import { lazy, Suspense } from 'react'
import { Routes, Route, useLocation } from 'react-router-dom'
import { AnimatePresence } from 'framer-motion'
import Sidebar from './components/Sidebar'
import ErrorBoundary from './components/ErrorBoundary'
import { ToastProvider } from './components/Toast'
import Spinner from './components/Spinner'
import AnimatedPage from './components/AnimatedPage'
// Home is eager — first thing users see
import Home from './pages/Home'

const Overview      = lazy(() => import('./pages/Overview'))
const PriceExplorer = lazy(() => import('./pages/PriceExplorer'))
const Screener      = lazy(() => import('./pages/Screener'))
const MLInsights    = lazy(() => import('./pages/MLInsights'))
const Analytics     = lazy(() => import('./pages/Analytics'))
const AnomalyLog    = lazy(() => import('./pages/AnomalyLog'))

function PageLoader() {
  return (
    <div className="flex items-center justify-center min-h-[60vh]">
      <Spinner size={32} />
    </div>
  )
}

export default function App() {
  const location = useLocation()

  return (
    <ToastProvider>
      <div className="flex min-h-screen bg-[#080d1a]">
        <Sidebar />
        <main className="flex-1 min-w-0 lg:ml-56 pt-16 lg:pt-0 px-4 py-4 lg:px-8 lg:py-6 overflow-auto">
          <ErrorBoundary>
            <Suspense fallback={<PageLoader />}>
              <AnimatePresence mode="wait" initial={false}>
                <Routes location={location} key={location.pathname}>
                  <Route path="/"          element={<AnimatedPage><Home /></AnimatedPage>} />
                  <Route path="/overview"  element={<AnimatedPage><Overview /></AnimatedPage>} />
                  <Route path="/prices"    element={<AnimatedPage><PriceExplorer /></AnimatedPage>} />
                  <Route path="/screener"  element={<AnimatedPage><Screener /></AnimatedPage>} />
                  <Route path="/ml"        element={<AnimatedPage><MLInsights /></AnimatedPage>} />
                  <Route path="/analytics" element={<AnimatedPage><Analytics /></AnimatedPage>} />
                  <Route path="/anomalies" element={<AnimatedPage><AnomalyLog /></AnimatedPage>} />
                </Routes>
              </AnimatePresence>
            </Suspense>
          </ErrorBoundary>
        </main>
      </div>
    </ToastProvider>
  )
}
