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
import type { Workspace } from './types'
import { PageHeading } from './ui'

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
    name: 'Conductor sag',
    method: 'IEEE 738 simplified heat balance',
    detail:
      'Peak weather-driven conductor heating index for overhead lines. Requires concurrent temperature, wind and solar irradiance. Actual clearance and line ratings require span geometry and electrical loading.',
  },
  {
    icon: Snowflake,
    name: 'Ice loading',
    method: 'ASCE 7-22 inspired screen',
    detail:
      'Peak combined freezing-temperature, precipitation and wind index for overhead lines. It flags weather favorable to accumulation. Structure design loads require site-specific analysis.',
  },
  {
    icon: Sprout,
    name: 'Soil saturation',
    method: 'Volumetric moisture index',
    detail:
      'Peak measured soil moisture scaled from a 12% wilting point to a 40% field capacity, clipped to 0–100. Local soil properties affect interpretation.',
  },
]
export function Methodology({ data }: { data: Workspace }) {
  return (
    <>
      <PageHeading
        title="Methodology"
        subtitle="How ClimaGrid translates weather into inspection screening evidence."
      />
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
                ? '48 fictional assets in central Washington'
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
            The demonstration is a reproducible weather scenario. A utility can import forecast
            inputs, or use the seven-day persistence baseline from its most recent scores. Neither
            method supplies calibrated prediction intervals.
          </p>
        </section>
      </div>
      <section className="panel method-indicators">
        <div className="panel-head">
          <div>
            <h2>Screening indicators</h2>
            <p>Four daily indicators derived from the open-source computational engine</p>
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
          <div className="resource-links">
            <a
              href="https://climagrid.readthedocs.io/en/latest/validation_notes.html"
              target="_blank"
              rel="noreferrer"
            >
              Validation notes <ExternalLink size={12} />
            </a>
            <a
              href="https://climagrid.readthedocs.io/en/latest/forecasting.html"
              target="_blank"
              rel="noreferrer"
            >
              Python forecasting <ExternalLink size={12} />
            </a>
            <a href="https://github.com/TemidireAdesiji/climagrid" target="_blank" rel="noreferrer">
              <Layers3 size={13} />
              Apache 2.0 source <ExternalLink size={12} />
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
