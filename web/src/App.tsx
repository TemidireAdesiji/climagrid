import { useEffect, useRef, useState } from 'react'
import {
  Activity,
  Wind,
  BookOpen,
  Building2,
  Check,
  ChevronRight,
  ChevronsUpDown,
  ClipboardCheck,
  ExternalLink,
  FileText,
  FlaskConical,
  Github,
  Grid2X2,
  Layers3,
  LayoutDashboard,
  Map as MapIcon,
  Menu,
  PanelLeft,
  X,
} from 'lucide-react'
import { loadWorkspace, resetDemo, selectWorkspace } from './api'
import type { ImportKind, Workspace, WorkspaceMode } from './types'
import { dateLabel, isReview } from './format'
import { Overview, TerritoryPage } from './Overview'
import { WeatherReview } from './WeatherReview'
import { ForecastPage } from './Forecast'
import { Methodology } from './Methodology'
import { AssetDetail } from './workflows/AssetRecord'
import { Inventory, Inspections } from './workflows/AssetRegister'
import { ImportDialog } from './workflows/CsvImport'
import { Reports } from './workflows/Reports'
import { PublicWeatherDialog } from './workflows/Weather'
import './workflows.css'

const pages = {
  overview: { label: 'Overview', title: 'System overview', icon: LayoutDashboard },
  map: { label: 'Territory map', title: 'Territory map', icon: MapIcon },
  assets: { label: 'Asset inventory', title: 'Asset inventory', icon: Layers3 },
  inspections: { label: 'Inspections', title: 'Inspection queue', icon: ClipboardCheck },
  review: { label: '72-hour review', title: '72-hour review', icon: Wind },
  forecast: { label: 'Stress forecast', title: 'Stress forecast', icon: Activity },
  reports: { label: 'Reports', title: 'Maintenance reports', icon: FileText },
  methodology: { label: 'Methodology', title: 'Methodology', icon: BookOpen },
} as const
export type Page = keyof typeof pages
const currentPage = (): Page => {
  const hash = window.location.hash.slice(1).split('?')[0]
  return Object.hasOwn(pages, hash) ? (hash as Page) : 'overview'
}
export const navigate = (page: Page) => {
  window.location.hash = page
}

function NavGroup({
  label,
  items,
  current,
  needsReview,
  onNavigate,
}: {
  label: string
  items: Page[]
  current: Page
  needsReview: number
  onNavigate: () => void
}) {
  return (
    <div className="nav-group">
      <div className="nav-group-label">{label}</div>
      {items.map((page) => {
        const Icon = pages[page].icon
        return (
          <a
            key={page}
            href={'#' + page}
            onClick={onNavigate}
            aria-current={current === page ? 'page' : undefined}
            className={'nav-link ' + (page === current ? 'active' : '')}
          >
            <Icon size={17} strokeWidth={1.7} />
            <span>{pages[page].label}</span>
            {page === 'inspections' && needsReview > 0 && (
              <span className="nav-count">{needsReview}</span>
            )}
          </a>
        )
      })}
    </div>
  )
}

function WorkspaceDialog({
  data,
  onChange,
  onClose,
}: {
  data: Workspace
  onChange: (v: Workspace) => void
  onClose: () => void
}) {
  const ref = useRef<HTMLDialogElement>(null)
  const [busy, setBusy] = useState(false),
    [error, setError] = useState('')
  useEffect(() => {
    ref.current?.showModal()
  }, [])
  const [confirmReset, setConfirmReset] = useState(false)
  const choose = async (mode: WorkspaceMode) => {
    if (mode === data.mode) {
      onClose()
      return
    }
    setBusy(true)
    setError('')
    try {
      onChange(await selectWorkspace(mode))
      onClose()
      navigate('overview')
    } catch (err) {
      setError((err as Error).message)
      setBusy(false)
    }
  }
  return (
    <dialog
      ref={ref}
      aria-labelledby="workspace-dialog-title"
      className="workspace-dialog"
      onCancel={onClose}
      onClick={(e) => {
        if (e.target === ref.current && !busy) onClose()
      }}
    >
      <div className="dialog-inner">
        <div className="dialog-heading">
          <h2 id="workspace-dialog-title">Switch workspace</h2>
          <button aria-label="Close" className="icon-button" onClick={onClose}>
            <X size={18} />
          </button>
        </div>
        <p>
          {data.public_demo
            ? 'Use synthetic files only. This public session lasts up to one hour and may end on restart.'
            : 'Explore the sample cooperative or work with your own equipment and observations.'}
        </p>
        {(['demo', 'utility'] as const).map((mode) => (
          <button
            disabled={busy}
            key={mode}
            className="workspace-choice"
            onClick={() => choose(mode)}
          >
            <span className="workspace-icon">
              {mode === 'demo' ? <FlaskConical /> : <Building2 />}
            </span>
            <span>
              <strong>
                {mode === 'demo'
                  ? 'Cascade Electric Cooperative'
                  : data.public_demo
                    ? 'Test imports'
                    : 'My utility'}
              </strong>
              <small>
                {mode === 'demo'
                  ? 'Synthetic assets and weather'
                  : 'Your imported assets and inspection records'}
              </small>
            </span>
            {data.mode === mode ? <Check size={18} /> : <ChevronRight size={18} />}
          </button>
        ))}
        {data.public_demo ? (
          <div className="storage-hint">
            {confirmReset && (
              <p role="alert">
                This clears test imports and inspection edits in this browser session.
              </p>
            )}
            <button
              className="btn"
              disabled={busy}
              onClick={async () => {
                if (!confirmReset) return setConfirmReset(true)
                setBusy(true)
                try {
                  onChange(await resetDemo())
                  onClose()
                  navigate('overview')
                } catch (err) {
                  setError((err as Error).message)
                  setBusy(false)
                }
              }}
            >
              {confirmReset ? 'Clear session and restore demo' : 'Reset demo'}
            </button>
          </div>
        ) : (
          <p className="storage-hint">
            {data.storage_mode === 'workstation'
              ? 'Workstation storage · Available across local browser profiles.'
              : 'Browser-isolated storage · Return in this browser profile to resume.'}
          </p>
        )}
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
      </div>
    </dialog>
  )
}

type Selection =
  { origin: 'register'; id: string } | { origin: 'outlook'; id: string; date: string }

export default function App() {
  const [page, setPage] = useState<Page>(currentPage)
  const [data, setData] = useState<Workspace | null>(null)
  const [loadError, setLoadError] = useState(''),
    [attempt, setAttempt] = useState(0)
  const [showNav, setShowNav] = useState(false),
    [switching, setSwitching] = useState(false)
  const [detail, setDetail] = useState<Selection | null>(null),
    [importKind, setImportKind] = useState<ImportKind | null>(null)
  const [publicWeather, setPublicWeather] = useState(false)
  const [announcement, setAnnouncement] = useState('')
  const toggleRef = useRef<HTMLButtonElement>(null)
  const sidebarRef = useRef<HTMLElement>(null)
  const mainRef = useRef<HTMLElement>(null)
  useEffect(() => {
    const change = () => {
      setPage(currentPage())
      setShowNav(false)
      setDetail(null)
      setImportKind(null)
      setPublicWeather(false)
      window.scrollTo(0, 0)
      mainRef.current?.focus({ preventScroll: true })
    }
    window.addEventListener('hashchange', change)
    return () => window.removeEventListener('hashchange', change)
  }, [])
  useEffect(() => {
    document.title = pages[page].title + ' · ClimaGrid'
  }, [page])
  useEffect(() => {
    let active = true
    loadWorkspace()
      .then((v) => {
        if (active) setData(v)
      })
      .catch(() => {
        if (active)
          setLoadError('The workspace could not be loaded. Check the connection and try again.')
      })
    return () => {
      active = false
    }
  }, [attempt])
  useEffect(() => {
    if (!showNav) return
    const sidebar = sidebarRef.current
    const visibleLinks = () =>
      Array.from(sidebar?.querySelectorAll<HTMLElement>('a, button') ?? []).filter(
        (e) => e.offsetParent !== null,
      )
    visibleLinks()[0]?.focus()
    const close = () => {
      setShowNav(false)
      toggleRef.current?.focus()
    }
    const handle = (e: KeyboardEvent) => {
      if (e.key === 'Escape') close()
      if (e.key === 'Tab') {
        const links = visibleLinks(),
          first = links[0],
          last = links.at(-1)
        if (e.shiftKey && document.activeElement === first) {
          e.preventDefault()
          last?.focus()
        } else if (!e.shiftKey && document.activeElement === last) {
          e.preventDefault()
          first?.focus()
        }
      }
    }
    const media = window.matchMedia('(min-width: 861px)')
    const resize = () => {
      if (media.matches) setShowNav(false)
    }
    media.addEventListener('change', resize)
    window.addEventListener('keydown', handle)
    return () => {
      media.removeEventListener('change', resize)
      window.removeEventListener('keydown', handle)
    }
  }, [showNav])
  const onUpdate = (v: Workspace) => {
    if (data?.mode !== v.mode) setDetail(null)
    setData(v)
    setAnnouncement('Workspace updated')
  }
  const onImport = (kind: ImportKind) => {
    setImportKind(kind)
    setAnnouncement('')
  }
  const selected = data?.assets.find((a) => a.asset_id === detail?.id)
  const openWorkspace = () => {
    setShowNav(false)
    setSwitching(true)
  }
  const local = data?.storage_mode === 'workstation' && data.mode === 'utility' && !data.public_demo
  const currentTitle = pages[page].label
  const needsReview = data?.assets.filter(isReview).length ?? 0
  const props = data
    ? {
        data,
        onAsset: (id: string) => setDetail({ origin: 'register', id }),
        onImport,
        onUpdate,
        onWeather: () => setPublicWeather(true),
      }
    : null
  return (
    <div className="app-shell">
      <a
        className="skip-link"
        href="#main-content"
        onClick={(e) => {
          e.preventDefault()
          mainRef.current?.focus()
        }}
      >
        Skip to content
      </a>
      {showNav && (
        <div
          className="mobile-scrim"
          onClick={() => {
            setShowNav(false)
            toggleRef.current?.focus()
          }}
        />
      )}
      <aside
        ref={sidebarRef}
        className={'sidebar ' + (showNav ? 'nav-open' : '')}
        aria-label="Workspace navigation"
      >
        <div className="brand-line">
          <a href="#overview" className="brand" aria-label="ClimaGrid overview">
            <img alt="" src="/climagrid.svg" />
            <span>ClimaGrid</span>
          </a>
          <button
            className="sidebar-close"
            onClick={() => {
              setShowNav(false)
              toggleRef.current?.focus()
            }}
            aria-label="Close navigation"
          >
            <X size={20} />
          </button>
        </div>
        <div className="brand-descriptor">Utility operations</div>
        <nav>
          <NavGroup
            label="Workspace"
            items={['overview', 'map', 'assets', 'inspections']}
            current={page}
            needsReview={needsReview}
            onNavigate={() => setShowNav(false)}
          />
          <NavGroup
            label="Analysis"
            items={local ? ['review', 'forecast', 'reports'] : ['forecast', 'reports']}
            current={page}
            needsReview={needsReview}
            onNavigate={() => setShowNav(false)}
          />
          <NavGroup
            label="Resources"
            items={['methodology']}
            current={page}
            needsReview={0}
            onNavigate={() => setShowNav(false)}
          />
        </nav>
        <div className="sidebar-bottom">
          <a
            className="source-link"
            href="https://github.com/TemidireAdesiji/climagrid"
            target="_blank"
            rel="noreferrer"
          >
            <Github size={16} /> Open source <ExternalLink size={12} />
          </a>
          <button className="org-switch" onClick={openWorkspace} disabled={!data}>
            <span className="org-monogram">
              <Building2 size={18} />
            </span>
            <span>
              <strong>{data?.mode === 'demo' ? 'Cascade Electric' : 'My utility'}</strong>
              <small>Switch workspace</small>
            </span>
            <ChevronsUpDown size={14} />
          </button>
        </div>
      </aside>
      <div className="main-shell" inert={showNav || undefined}>
        <header className="topbar">
          <div className="breadcrumb">
            <button
              ref={toggleRef}
              className="mobile-toggle icon-button"
              onClick={() => setShowNav(true)}
              aria-label="Open navigation"
              aria-expanded={showNav}
            >
              <Menu size={20} />
            </button>
            <PanelLeft size={16} className="desktop-crumb-icon" />
            <span className="workspace-crumb">Workspace</span>
            <ChevronRight size={12} className="crumb-divider" />
            <strong>{currentTitle}</strong>
          </div>
          {data && (
            <div className="header-right">
              <button
                aria-label={
                  data.mode === 'demo' ? 'Demo workspace · Synthetic demo' : 'Utility workspace'
                }
                className={'mode-pill ' + (data.mode === 'demo' ? '' : 'utility-pill')}
                onClick={openWorkspace}
              >
                {data.mode === 'demo' ? <FlaskConical size={13} /> : <Grid2X2 size={13} />}{' '}
                {data.mode === 'demo' ? 'Synthetic demo' : 'Utility workspace'}
              </button>
              <span className="header-separator" />
              <span className="data-date">
                {page === 'review' && local
                  ? 'Local workstation'
                  : data.as_of
                    ? (data.mode === 'demo' ? 'Reference scenario date · ' : 'Data as of ') +
                      dateLabel(data.as_of)
                    : 'Awaiting observations'}
              </span>
            </div>
          )}
        </header>
        <main id="main-content" ref={mainRef} tabIndex={-1}>
          {data?.public_demo && (
            <aside className="evaluation-banner" aria-label="Evaluation context">
              <span>
                <strong>Evaluation workspace</strong> ·{' '}
                {data.mode === 'demo' ? 'Representative synthetic dataset.' : 'Test imports.'}
              </span>
              <a href="#methodology">Verify calculations →</a>
            </aside>
          )}
          {data?.mode === 'demo' && data.as_of && (
            <p className="mobile-scenario-date">
              Reference scenario date · {dateLabel(data.as_of)}
            </p>
          )}
          {!data && (
            <div className="load-state" role="status">
              {loadError ? (
                <>
                  <h2>Workspace unavailable</h2>
                  <p>{loadError}</p>
                  <button
                    className="btn"
                    onClick={() => {
                      setLoadError('')
                      setAttempt((a) => a + 1)
                    }}
                  >
                    Try again
                  </button>
                </>
              ) : (
                <>
                  <img src="/climagrid.svg" alt="" />
                  <p>Loading your workspace…</p>
                </>
              )}
            </div>
          )}
          {data && props && (
            <>
              {page === 'overview' && <Overview {...props} />}
              {page === 'map' && <TerritoryPage {...props} />}
              {page === 'assets' && <Inventory {...props} />}
              {page === 'inspections' && <Inspections {...props} />}
              {page === 'forecast' && (
                <ForecastPage
                  data={data}
                  onImport={onImport}
                  key={data.mode}
                  onAsset={(id, date) => setDetail({ origin: 'outlook', id, date })}
                />
              )}
              {page === 'review' &&
                (local ? (
                  <WeatherReview />
                ) : (
                  <section className="panel weather-panel">
                    <h1>72-hour review</h1>
                    <p>Open My utility on a local workstation to review NWS forecasts.</p>
                    <a className="btn" href="#forecast">
                      Stress forecast
                    </a>
                  </section>
                ))}
              {page === 'reports' && <Reports {...props} />}
              {page === 'methodology' && <Methodology data={data} />}
            </>
          )}
        </main>
      </div>
      {switching && data && (
        <WorkspaceDialog
          data={data}
          onClose={() => setSwitching(false)}
          onChange={(v) => {
            setDetail(null)
            onUpdate(v)
          }}
        />
      )}
      {importKind && data && (
        <ImportDialog
          data={data}
          kind={importKind}
          onClose={() => setImportKind(null)}
          onUpdate={onUpdate}
        />
      )}
      {publicWeather && data && (
        <PublicWeatherDialog
          data={data}
          onUpdate={onUpdate}
          onClose={() => setPublicWeather(false)}
        />
      )}
      {selected && data && (
        <AssetDetail
          data={data}
          asset={selected}
          outlookDate={detail?.origin === 'outlook' ? detail.date : undefined}
          onClose={() => setDetail(null)}
          onUpdate={onUpdate}
        />
      )}
      <div className="sr-only" aria-live="polite">
        {announcement}
      </div>
    </div>
  )
}
