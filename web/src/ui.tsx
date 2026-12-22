import { ArrowRight, RadioTower, Upload } from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import type { Page } from './App'

export function PageHeading({
  title,
  subtitle,
  children,
}: {
  title: string
  subtitle?: string
  children?: React.ReactNode
}) {
  return (
    <div className="page-heading">
      <div>
        <h1>{title}</h1>
        {subtitle && <p>{subtitle}</p>}
      </div>
      {children && <div className="heading-actions">{children}</div>}
    </div>
  )
}

export function EmptyPanel({
  icon: Icon = RadioTower,
  title,
  children,
  action,
}: {
  icon?: LucideIcon
  title: string
  children: React.ReactNode
  action?: React.ReactNode
}) {
  return (
    <div className="empty-panel">
      <Icon size={29} />
      <h3>{title}</h3>
      <p>{children}</p>
      {action}
    </div>
  )
}

export function ImportButton({
  onClick,
  label = 'Import assets',
}: {
  onClick: () => void
  label?: string
}) {
  return (
    <button className="btn" onClick={onClick}>
      <Upload size={15} />
      {label}
    </button>
  )
}
export function CardLink({ page, children }: { page: Page; children: React.ReactNode }) {
  return (
    <a className="card-link" href={'#' + page}>
      {children}
      <ArrowRight size={14} />
    </a>
  )
}
