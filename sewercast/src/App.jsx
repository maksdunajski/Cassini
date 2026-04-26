import { useState, useEffect } from 'react'
import { MapContainer, TileLayer, CircleMarker, Popup } from 'react-leaflet'
import 'leaflet/dist/leaflet.css'
import './App.css'

const BACKEND_URL = 'http://localhost:8000'
const OSLO_CENTER = [59.9139, 10.7522]
const REFRESH_INTERVAL = 3_000

function riskColor(score) {
  if (score >= 70) return '#ef4444'
  if (score >= 40) return '#f59e0b'
  return '#22c55e'
}

function riskLabel(score) {
  if (score >= 70) return 'HIGH'
  if (score >= 40) return 'MEDIUM'
  return 'LOW'
}

function StatCard({ label, value, unit }) {
  return (
    <div className="stat-card">
      <span className="stat-label">{label}</span>
      <span className="stat-value">
        {value !== null ? value : '—'}
        {value !== null && <span className="stat-unit"> {unit}</span>}
      </span>
    </div>
  )
}

function OutfallRow({ outfall }) {
  const color = riskColor(outfall.risk)
  const label = riskLabel(outfall.risk)
  return (
    <div className="outfall-row">
      <div className="outfall-info">
        <span className="outfall-name">{outfall.name}</span>
        <span className="outfall-type">{outfall.type.replace(/_/g, ' ')}</span>
      </div>
      <div className="outfall-risk" style={{ '--risk-color': color }}>
        <span className="risk-bar-bg">
          <span className="risk-bar-fill" style={{ width: `${Math.min(outfall.risk, 100)}%`, background: color }} />
        </span>
        <span className="risk-badge" style={{ background: color }}>
          {label} {Math.round(outfall.risk)}%
        </span>
      </div>
    </div>
  )
}

export default function App() {
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)
  const [lastUpdated, setLastUpdated] = useState(null)
  const [loading, setLoading] = useState(true)

  async function fetchData() {
    try {
      const resp = await fetch(`${BACKEND_URL}/api/risk-scores?t=${Date.now()}`, {
        cache: 'no-store',
      })
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`)
      const json = await resp.json()
      console.log('[risk-scores]', json.latest_iot_moisture_pct, '→ risk', json.combined_risk_pct)
      setData(json)
      setError(null)
      setLastUpdated(new Date())
    } catch (e) {
      setError(e.message)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    fetchData()
    const id = setInterval(fetchData, REFRESH_INTERVAL)
    return () => clearInterval(id)
  }, [])

  return (
    <div className="app">
      <header className="top-bar">
        <div className="brand">
          <svg className="brand-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
            <path d="M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2z"/>
            <path d="M2 12h4M18 12h4M12 2v4M12 18v4"/>
            <circle cx="12" cy="12" r="3"/>
          </svg>
          <h1>SewerCast</h1>
          <span className="brand-tagline">Sewer Overflow Risk Monitor</span>
        </div>
        <div className="top-bar-right">
          {lastUpdated && (
            <span className="last-updated">
              Updated {lastUpdated.toLocaleTimeString()}
            </span>
          )}
          <span className={`status-dot ${error ? 'status-error' : 'status-ok'}`} title={error || 'Live'} />
        </div>
      </header>

      <div className="main-layout">
        <aside className="sidebar">
          <section className="sidebar-section">
            <h2>City Overview</h2>
            <p className="sidebar-city">{data?.city ?? 'Oslo'}</p>
            <div className="stats-grid">
              <StatCard
                label="Forecast Rain"
                value={data?.forecast_rain_mm ?? null}
                unit="mm"
              />
              <StatCard
                label="Satellite Moisture"
                value={data?.satellite_moisture_pct ?? null}
                unit="%"
              />
              <StatCard
                label="IoT Soil Moisture"
                value={data?.latest_iot_moisture_pct != null ? Math.round(data.latest_iot_moisture_pct) : null}
                unit="%"
              />
              <StatCard
                label="Soil Saturation"
                value={data?.soil_saturation_pct ?? null}
                unit="%"
              />
              <StatCard
                label="Combined Risk"
                value={data?.combined_risk_pct ?? null}
                unit="%"
              />
            </div>
          </section>

          <section className="sidebar-section">
            <h2>Outfall Risk Scores</h2>
            {loading && <p className="muted">Loading…</p>}
            {error && (
              <p className="error-msg">
                Backend unavailable — start the FastAPI server on port 8000.
              </p>
            )}
            {data?.outfalls?.map(o => (
              <OutfallRow key={o.id} outfall={o} />
            ))}
          </section>

          <section className="sidebar-section legend">
            <h2>Risk Legend</h2>
            <div className="legend-items">
              <span className="legend-dot" style={{ background: '#22c55e' }} /> Low (&lt;40%)
              <span className="legend-dot" style={{ background: '#f59e0b' }} /> Medium (40–70%)
              <span className="legend-dot" style={{ background: '#ef4444' }} /> High (&gt;70%)
            </div>
          </section>

          <section className="sidebar-section">
            <h2>Data Sources</h2>
            <ul className="sources-list">
              <li>Sentinel-1 SAR via Copernicus openEO</li>
              <li>Open-Meteo weather forecast</li>
              <li>KINEIS IoT sensors</li>
            </ul>
          </section>
        </aside>

        <main className="map-container">
          <MapContainer
            center={OSLO_CENTER}
            zoom={14}
            style={{ height: '100%', width: '100%' }}
            zoomControl={true}
          >
            <TileLayer
              attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
              url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
            />
            {data?.outfalls?.map(outfall => (
              <CircleMarker
                key={outfall.id}
                center={[outfall.lat, outfall.lng]}
                radius={18}
                pathOptions={{
                  fillColor: riskColor(outfall.risk),
                  fillOpacity: 0.85,
                  color: '#fff',
                  weight: 2,
                }}
              >
                <Popup>
                  <div className="popup-content">
                    <strong>{outfall.name}</strong>
                    <span className="popup-type">{outfall.type.replace(/_/g, ' ')}</span>
                    <span
                      className="popup-risk"
                      style={{ color: riskColor(outfall.risk) }}
                    >
                      {riskLabel(outfall.risk)} RISK — {Math.round(outfall.risk)}%
                    </span>
                    <span className="popup-coords">
                      {outfall.lat.toFixed(4)}°N, {outfall.lng.toFixed(4)}°E
                    </span>
                  </div>
                </Popup>
              </CircleMarker>
            ))}
          </MapContainer>
        </main>
      </div>
    </div>
  )
}
