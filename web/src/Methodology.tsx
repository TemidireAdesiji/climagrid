import {
  Activity,
  BookOpen,
  ExternalLink,
  FlaskConical,
  Layers3,
  Snowflake,
  Sprout,
  Sun,
  ThermometerSun,
} from 'lucide-react'
import { ReferenceChecks } from './ReferenceChecks'
import type { Workspace } from './types'
import { PageHeading } from './ui'

const contact = 'temidire_adesiji@brown.edu'

const indicators = [
  {
    icon: ThermometerSun,
    name: 'Heat exposure',
    method: 'Ambient heat screen',
    detail:
      'Fraction of a UTC day above 35 °C. All 24 hourly temperatures are required. For example, 12 hot hours contribute 50 points.',
  },
  {
    icon: Sun,
    name: 'Line heating',
    method: 'Weather-only heating proxy',
    detail:
      'Peak weather-driven conductor heating index for overhead lines. Requires concurrent temperature, wind and solar irradiance. Actual clearance and line ratings require span geometry and electrical loading.',
  },
  {
    icon: Snowflake,
    name: 'Icing conditions',
    method: 'Weather-only icing heuristic',
    detail:
      'Peak combined freezing-temperature, precipitation and wind index for overhead lines. It flags weather favorable to accumulation. Structure design loads require site-specific analysis.',
  },
  {
    icon: Sprout,
    name: 'Soil moisture',
    method: 'Volumetric moisture index',
    detail:
      'Peak supplied moisture scaled between illustrative reference levels of 12% and 40%, clipped to 0–100. Local soil properties affect interpretation.',
  },
]
export function Methodology({ data }: { data: Workspace }) {
  return (
    <>
      <PageHeading title="Methodology" />
      <div className="method-grid">
        <section className="panel method-body">
          <span className="section-symbol">
            <Activity size={20} />
          </span>
          <h2>Understanding the score</h2>
          <p>
            For each asset and UTC day, ClimaGrid selects the largest available, applicable
            indicator, multiplies it by 100 and rounds to the nearest integer. The asset record
            identifies the leading indicator, its units and the recommended engineering review.
          </p>
          <div className="bands-explained">
            <span>
              <i className="dot low" />
              Low <b>0–39</b>
            </span>
            <span>
              <i className="dot elevated" />
              Elevated <b>40–69</b>
            </span>
            <span>
              <i className="dot high" />
              High <b>70–100</b>
            </span>
          </div>
          <p>
            These are pilot review thresholds. The inspection queue brings elevated and high scores
            forward. An operator can schedule any asset from its record. Field decisions and
            observations are stored separately.
          </p>
          <h3>Coverage and comparability</h3>
          <p>
            Current scores refer to the latest UTC observation day in the workspace. Missing
            measurements stay unknown. The daily fleet mean includes only scored assets. Check
            sample coverage before comparing two sites.
          </p>
        </section>
        <section className="panel method-body">
          <span className="section-symbol mint">
            <FlaskConical size={20} />
          </span>
          <h2>Workspace provenance</h2>
          <dl className="method-dl">
            <dt>Equipment</dt>
            <dd>
              {data.mode === 'demo'
                ? '48 representative assets in central Washington'
                : 'Imported utility register'}
            </dd>
            <dt>Environmental history</dt>
            <dd>
              {data.mode === 'demo'
                ? '30 days of synthetic hourly weather'
                : 'Uploaded observations or operator-requested NASA POWER history'}
            </dd>
            <dt>Outlook</dt>
            <dd>{data.forecast_method}</dd>
          </dl>
          <p>
            The demonstration uses synthetic data that do not represent actual utility
            infrastructure or operational records. A utility can import forecast inputs, or use the
            seven-day persistence baseline from its most recent scores. Neither method supplies
            calibrated prediction intervals.
          </p>
        </section>
      </div>
      <ReferenceChecks />
      <section className="panel method-indicators">
        <div className="panel-head">
          <div>
            <h2>Screening indicators</h2>
          </div>
        </div>
        <div className="indicator-grid">
          {indicators.map(({ icon: Icon, name, method, detail }) => (
            <article key={name}>
              <Icon size={20} />
              <h3>{name}</h3>
              <small>{method}</small>
              <p>{detail}</p>
            </article>
          ))}
        </div>
      </section>
      <section className="panel method-body research">
        <span className="section-symbol">
          <BookOpen size={19} />
        </span>
        <div>
          <h2>Research and validation</h2>
          <p>
            Environmental exposure can help select sites for engineering review. ClimaGrid’s
            published evaluation did not establish a generalizable relationship to outages.
            Asset-level failure, loading and maintenance records are needed to validate a
            utility-specific reliability model.
          </p>
          <p>
            ClimaGrid is an independent open-source project. The contact address does not imply
            sponsorship or endorsement by Brown University.
          </p>
          <div className="resource-links">
            <a
              href="https://github.com/TemidireAdesiji/climagrid/blob/main/docs/validation_notes.md"
              target="_blank"
              rel="noreferrer"
            >
              Validation notes <ExternalLink size={12} />
            </a>
            <a
              href="https://github.com/TemidireAdesiji/climagrid/blob/main/docs/engineering_audit.md"
              target="_blank"
              rel="noreferrer"
            >
              Engineering audit <ExternalLink size={12} />
            </a>
            <a href="https://github.com/TemidireAdesiji/climagrid" target="_blank" rel="noreferrer">
              <Layers3 size={13} />
              Apache 2.0 source <ExternalLink size={12} />
            </a>
            <a
              href={`mailto:${contact}?subject=ClimaGrid%20engineering%20feedback&body=Synthetic%20case%20ID%3A%0AExpected%3A%0AObserved%3A%0ALimitations%3A%0AExclude%20all%20utility%20data.`}
            >
              Email feedback
            </a>
            <a
              href={`mailto:${contact}?subject=ClimaGrid%20controlled%20pilot&body=Please%20describe%20your%20objective%20without%20sensitive%20data.`}
            >
              Request a pilot
            </a>
            <a href="/maps/SOURCES.txt" target="_blank" rel="noreferrer">
              Map credits <ExternalLink size={12} />
            </a>
          </div>
        </div>
      </section>
    </>
  )
}
