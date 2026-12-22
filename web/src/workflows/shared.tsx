import { useEffect, useId, useRef } from 'react'
import type { ReactNode } from 'react'
import { CalendarDays, CircleCheck, ClipboardList, FolderOpen, Upload, X } from 'lucide-react'
import { bandNames } from '../format'
import type { Asset, Band, ImportKind, Status, Workspace } from '../types'

export interface ViewProps {
  data: Workspace
  onAsset: (id: string) => void
  onImport: (kind: ImportKind) => void
  onUpdate: (data: Workspace) => void
  onWeather: () => void
}
export const statusNames: Record<Status, string> = {
  open: 'Open',
  scheduled: 'Scheduled',
  complete: 'Complete',
}

export function isPriority(asset: Asset) {
  return asset.band === 'high' || asset.band === 'elevated'
}

export function displayType(type: string) {
  const words = type?.replace(/[_-]+/g, ' ').trim()
  return words ? words[0].toUpperCase() + words.slice(1) : 'Unspecified'
}

export function BandPill({ band }: { band: Band }) {
  return (
    <span className={'wf-pill wf-band-' + band}>
      <i aria-hidden="true" />
      {bandNames[band]}
    </span>
  )
}

export function StateMark({ status }: { status: Status }) {
  const Icon =
    status === 'complete' ? CircleCheck : status === 'scheduled' ? CalendarDays : ClipboardList
  return (
    <span className={'wf-state wf-state-' + status}>
      <Icon size={14} aria-hidden="true" />
      {statusNames[status]}
    </span>
  )
}

export function PageHeading({
  title,
  children,
  action,
}: {
  title: string
  children?: ReactNode
  action?: ReactNode
}) {
  return (
    <header className="wf-page-heading">
      <div>
        <h1>{title}</h1>
        {children && <p>{children}</p>}
      </div>
      {action}
    </header>
  )
}

export function EmptyState({
  title,
  children,
  action,
}: {
  title: string
  children: ReactNode
  action?: ReactNode
}) {
  return (
    <div className="wf-empty">
      <span className="wf-empty-icon">
        <FolderOpen size={25} />
      </span>
      <h3>{title}</h3>
      <p>{children}</p>
      {action}
    </div>
  )
}

export function UploadButton({
  children,
  onClick,
  quiet = false,
}: {
  children: ReactNode
  onClick: () => void
  quiet?: boolean
}) {
  return (
    <button className={'wf-btn ' + (quiet ? 'wf-secondary' : 'wf-primary')} onClick={onClick}>
      <Upload size={16} />
      {children}
    </button>
  )
}

export function Dialog({
  title,
  children,
  onClose,
  drawer = false,
  busy = false,
}: {
  title: string
  children: ReactNode
  onClose: () => void
  drawer?: boolean
  busy?: boolean
}) {
  const ref = useRef<HTMLDialogElement>(null)
  const label = useId()
  useEffect(() => {
    const dialog = ref.current!
    const opener = document.activeElement
    const original = document.body.style.overflow
    dialog.showModal()
    document.body.style.overflow = 'hidden'
    return () => {
      dialog.close()
      if (opener instanceof HTMLElement) opener.focus({ preventScroll: true })
      document.body.style.overflow = original
    }
  }, [])
  return (
    <dialog
      ref={ref}
      className={'wf-modal ' + (drawer ? 'wf-drawer' : '')}
      aria-labelledby={label}
      onCancel={(e) => {
        e.preventDefault()
        if (!busy) onClose()
      }}
      onClick={(e) => {
        if (!busy && e.target === e.currentTarget) {
          const bounds = e.currentTarget.getBoundingClientRect()
          if (
            e.clientX < bounds.left ||
            e.clientX > bounds.right ||
            e.clientY < bounds.top ||
            e.clientY > bounds.bottom
          )
            onClose()
        }
      }}
    >
      <div className="wf-modal-head">
        <h2 id={label}>{title}</h2>
        <button className="wf-icon-btn" aria-label="Close dialog" disabled={busy} onClick={onClose}>
          <X size={19} />
        </button>
      </div>
      {children}
    </dialog>
  )
}
