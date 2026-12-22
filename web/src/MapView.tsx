import { useEffect, useRef, useState } from 'react'
import L from 'leaflet'
import { Check, ChevronDown, Crosshair, Layers3, Minus, Plus } from 'lucide-react'
import type { Asset, Band, Basemap } from './types'
import { bandNames } from './format'
import 'leaflet/dist/leaflet.css'
import './map.css'

type Marker = Pick<Asset, 'asset_id' | 'area' | 'name' | 'lat' | 'lon' | 'band' | 'score'> & {
  gustLabel?: string
}
const colors: Record<Band, string> = {
  high: '#ff876f',
  elevated: '#f6bd5d',
  low: '#72d7bc',
  unknown: '#b0b7c7',
}
const townLabels: [string, number, number, string][] = [
  ['Leavenworth', 47.596, -120.664, 'town'],
  ['Cashmere', 47.524, -120.479, 'town'],
  ['Wenatchee', 47.405, -120.321, 'city'],
  ['Entiat', 47.686, -120.23, 'town'],
  ['Waterville', 47.645, -120.073, 'town'],
  ['Malaga', 47.377, -120.114, 'town'],
  ['Chelan', 47.84, -120.03, 'town'],
  ['Quincy', 47.235, -119.852, 'town'],
  ['Wenatchee Mountains', 47.398, -120.651, 'mountains'],
  ['Columbia River', 47.55, -120.271, 'river'],
  ['Columbia Plateau', 47.448, -119.898, 'mountains'],
]
const region = L.latLngBounds([46.63, -122.05], [48.36, -118.42])
const rasterCache = new Map<string, Promise<HTMLImageElement>>()

function loadRaster(url: string) {
  if (!rasterCache.has(url)) {
    rasterCache.set(
      url,
      new Promise<HTMLImageElement>((resolve, reject) => {
        const img = new Image()
        img.onload = () => resolve(img)
        img.onerror = () => {
          rasterCache.delete(url)
          reject(new Error('Map background unavailable'))
        }
        img.src = url
      }),
    )
  }
  return rasterCache.get(url)!
}

// Rasterize only the visible tiles. A global map stretched into one DOM image
// can exceed browser texture/position limits when zooming to a single site.
function basemap(terrain: boolean) {
  class OfflineTiles extends L.GridLayer {
    override createTile(coords: L.Coords, done: L.DoneCallback) {
      const element = document.createElement('canvas')
      element.width = element.height = 256
      const ctx = element.getContext('2d')!
      const n = 2 ** coords.z
      const x = ((coords.x % n) + n) % n
      const extent = [
        0.16097259521484375, 0.3461151123046875, 0.17105484008789062, 0.3532295227050781,
      ]
      const layers: [string, number[]][] = [['/maps/world-reference.webp', [0, 0, 1, 1]]]
      if (
        (x + 1) / n > extent[0] &&
        x / n < extent[2] &&
        (coords.y + 1) / n > extent[1] &&
        coords.y / n < extent[3]
      ) {
        if (terrain) layers.push(['/maps/wenatchee-relief.webp', extent])
        layers.push(['/maps/wenatchee-reference.webp', extent])
      }
      Promise.all(layers.map(async ([url, bounds]) => ({ img: await loadRaster(url), b: bounds })))
        .then((images) => {
          for (const { img, b } of images) {
            const w = b[2] - b[0],
              h = b[3] - b[1]
            const sx = ((x / n - b[0]) * img.width) / w,
              sy = ((coords.y / n - b[1]) * img.height) / h
            ctx.drawImage(img, sx, sy, img.width / (n * w), img.height / (n * h), 0, 0, 256, 256)
          }
          done(undefined, element)
        })
        .catch(() => done(new Error('Map background unavailable'), element))
      return element
    }
  }
  return new OfflineTiles({ tileSize: 256, keepBuffer: 1, noWrap: false, attribution: '' })
}

// Use the shortest longitude arc, including inventories spanning the date line.
function positions(assets: Marker[]) {
  const sorted = assets.map((a) => (a.lon + 360) % 360).sort((a, b) => a - b)
  let gap = -1,
    start = 0
  sorted.forEach((v, i) => {
    const next = i + 1 < sorted.length ? sorted[i + 1] : sorted[0] + 360
    if (next - v > gap) {
      gap = next - v
      start = next % 360
    }
  })
  const shift = start > 180 ? 360 : 0
  return assets.map((asset) => {
    const lon = (asset.lon + 360) % 360
    const lat = Math.min(85.0511, Math.max(-85.0511, asset.lat))
    return { asset, location: L.latLng(lat, lon + (lon < start ? 360 : 0) - shift) }
  })
}

type MapProps = {
  assets: Marker[]
  onAsset: (id: string) => void
  expanded?: boolean
  demo?: boolean
  basemapInfo?: Basemap | null
}
export function MapView({
  assets,
  onAsset,
  expanded = false,
  demo = false,
  basemapInfo,
}: MapProps) {
  const host = useRef<HTMLDivElement>(null),
    mapRef = useRef<L.Map | null>(null)
  const fitRef = useRef<() => void>(() => {})
  const handle = useRef(onAsset)
  handle.current = onAsset
  const [utilityLayer, setUtilityLayer] = useState(true)
  const [terrain, setTerrain] = useState(true),
    [labels, setLabels] = useState(true)
  const [layers, setLayers] = useState(false),
    [mapState, setMapState] = useState({ zoom: 9, local: true })
  const [error, setError] = useState(false)
  const useUtility = Boolean(basemapInfo && utilityLayer)
  const styleName = useUtility ? 'Utility map' : terrain && mapState.local ? 'Terrain' : 'Reference'
  const maxZoom = Math.max(15, basemapInfo?.max_zoom ?? 0)
  const groupControl = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!host.current) return
    const map = L.map(host.current, {
      zoomControl: false,
      attributionControl: false,
      zoomSnap: 0.25,
      zoomDelta: 0.75,
      minZoom: 1,
      maxZoom,
      scrollWheelZoom: expanded,
      preferCanvas: true,
      zoomAnimation: false,
      worldCopyJump: false,
      tapTolerance: 12,
      keyboard: true,
    }).setView([47.5, -120.3], 9)
    mapRef.current = map
    L.control.scale({ position: 'bottomleft', imperial: false, maxWidth: 60 }).addTo(map)
    const update = () =>
      setMapState({ zoom: map.getZoom(), local: region.contains(map.getCenter().wrap()) })
    map.on('moveend zoomend', update)
    const observer = new ResizeObserver(() => {
      map.invalidateSize()
      fitRef.current()
    })
    observer.observe(host.current)
    return () => {
      observer.disconnect()
      // Leaflet can deliver a debounced resize event after removing the map pane.
      map.off('moveend zoomend', update)
      map.remove()
      mapRef.current = null
    }
  }, [expanded, maxZoom])
  useEffect(() => {
    const map = mapRef.current
    if (!map) return
    const grid = basemap(terrain).addTo(map)
    const fail = () => setError(true)
    grid.on('tileerror', fail)
    return () => {
      grid.off('tileerror', fail)
      grid.remove()
    }
  }, [terrain, expanded, maxZoom])
  useEffect(() => {
    const map = mapRef.current
    if (!map || !useUtility || !basemapInfo) return
    const overlay = L.tileLayer('/api/basemap/{z}/{x}/{y}', {
      minZoom: basemapInfo.min_zoom,
      maxZoom,
      maxNativeZoom: basemapInfo.max_zoom,
      zIndex: 2,
      errorTileUrl: L.Util.emptyImageUrl,
    }).addTo(map)
    return () => {
      overlay.remove()
    }
  }, [basemapInfo, useUtility, expanded, maxZoom])
  useEffect(() => {
    const map = mapRef.current
    if (!map) return
    const points = positions(assets)
    const fit = () => {
      if (!points.length) {
        map.setView(demo ? [47.5, -120.31] : [30, -25], demo ? 9 : 2)
        return
      }
      const bounds = L.latLngBounds(points.map((p) => p.location))
      const pad = expanded ? 50 : 31
      map.fitBounds(bounds, {
        paddingTopLeft: [pad + 15, expanded ? pad : 78],
        paddingBottomRight: [pad + 15, expanded ? pad : 39],
        maxZoom: points.length === 1 ? 10 : 12,
        animate: false,
      })
    }
    fitRef.current = fit
    fit()
    const markers = L.layerGroup().addTo(map)
    function renderMarkers() {
      if (!map) return
      markers.clearLayers()
      type Group = { items: Marker[]; point: L.Point; location: L.LatLng }
      const groups: Group[] = []
      for (const { asset, location } of [...points].sort(
        (a, b) =>
          (b.asset.score ?? -1) - (a.asset.score ?? -1) ||
          a.asset.asset_id.localeCompare(b.asset.asset_id),
      )) {
        const pixel = map.project(location, map.getZoom())
        const near = groups.find((g) => g.point.distanceTo(pixel) < (expanded ? 17 : 19))
        if (near) near.items.push(asset)
        else groups.push({ items: [asset], point: pixel, location })
      }
      for (const { items, location } of groups) {
        const first = items[0],
          many = items.length > 1
        const dot = document.createElement('span')
        dot.className = 'geo-pin band-' + first.band + (many ? ' geo-group' : '')
        dot.style.setProperty('--pin-color', colors[first.band])
        if (many) dot.textContent = String(items.length)
        const label = many
          ? items.length + ' assets near ' + (first.area || first.name)
          : (first.gustLabel ?? first.name + ' · ' + bandNames[first.band] + ' exposure')
        const size = many ? 22 : 14
        const marker = L.marker(location, {
          title: label,
          alt: label,
          icon: L.divIcon({
            className: 'geo-icon',
            html: dot,
            iconSize: [size, size],
            iconAnchor: [size / 2, size / 2],
          }),
        }).addTo(markers)
        marker.getElement()?.setAttribute('aria-label', label)
        marker.on('click', () => {
          if (!many) {
            handle.current(first.asset_id)
            return
          }
          const list = document.createElement('div')
          list.className = 'geo-popup'
          const heading = document.createElement('strong')
          heading.textContent = items.length + ' nearby assets'
          list.append(heading)
          for (const a of items) {
            const button = document.createElement('button')
            button.textContent = a.gustLabel ?? a.name + ' · ' + (a.score ?? 'Unscored')
            button.onclick = () => {
              map.closePopup()
              handle.current(a.asset_id)
            }
            list.append(button)
          }
          L.popup({ closeButton: true, maxWidth: 235 })
            .setLatLng(location)
            .setContent(list)
            .openOn(map)
        })
      }
    }
    renderMarkers()
    map.on('zoomend', renderMarkers)
    return () => {
      map.off('zoomend', renderMarkers)
      map.closePopup()
      markers.remove()
      fitRef.current = () => {}
    }
  }, [assets, demo, expanded, maxZoom])
  useEffect(() => {
    const map = mapRef.current
    if (!map || !labels || useUtility) return
    const group = L.layerGroup().addTo(map)
    const render = () => {
      group.clearLayers()
      if (map.getZoom() < 7 || map.getZoom() > 13) return
      const taken: L.Bounds[] = assets.map((a) => {
        const center = map.latLngToContainerPoint([a.lat, a.lon])
        return L.bounds(center.subtract([9, 9]), center.add([9, 9]))
      })
      const size = map.getSize()
      const insetTop = expanded ? 5 : 60
      // Try alternative label positions before dropping a place name. A label
      // never obscures a selectable site, map control, or another place label.
      taken.push(
        L.bounds([0, expanded ? 0 : size.y - 42], [100, expanded ? 47 : size.y]),
        L.bounds([size.x - 49, size.y - 136], [size.x, size.y]),
      )
      const places = [...townLabels].sort(
        (a, b) => Number(b[3] === 'city') - Number(a[3] === 'city'),
      )
      for (const [label, lat, lon, kind] of places) {
        const at = map.latLngToContainerPoint([lat, lon])
        const width = kind === 'mountains' ? 106 : label.length * (kind === 'city' ? 7.6 : 6.3) + 4
        const height = kind === 'mountains' ? 24 : 17
        const candidates = [
          [0, 12],
          [4, -17],
          [19, 0],
          [-19, 0],
          [0, 29],
          [0, -32],
          [29, 16],
          [-29, -16],
          [41, 3],
          [-41, 3],
          [-60, -14],
          [-60, 15],
          [56, 15],
          [0, 43],
        ]
        for (const [dx, dy] of candidates) {
          const x = at.x + dx - width / 2,
            y = at.y + dy
          const box = L.bounds([x - 1, y - 1], [x + width + 1, y + height + 1])
          if (
            x < 4 ||
            x + width > size.x - 4 ||
            y < insetTop ||
            y + height > size.y - 16 ||
            taken.some((b) => b.intersects(box))
          )
            continue
          taken.push(box)
          const text = document.createElement('span')
          text.textContent = label
          L.marker([lat, lon], {
            interactive: false,
            keyboard: false,
            zIndexOffset: -800,
            icon: L.divIcon({
              className: 'geo-label geo-' + kind,
              html: text,
              iconSize: [width, height],
              iconAnchor: [width / 2 - dx, -dy],
            }),
          }).addTo(group)
          break
        }
      }
    }
    render()
    map.on('moveend zoomend resize', render)
    return () => {
      map.off('moveend zoomend resize', render)
      group.remove()
    }
  }, [labels, expanded, assets, useUtility, maxZoom])
  useEffect(() => {
    if (!layers) return
    const close = (event: MouseEvent) => {
      if (!groupControl.current?.contains(event.target as Node)) setLayers(false)
    }
    const escape = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        setLayers(false)
        groupControl.current?.querySelector('button')?.focus()
      }
    }
    document.addEventListener('click', close)
    document.addEventListener('keydown', escape)
    return () => {
      document.removeEventListener('click', close)
      document.removeEventListener('keydown', escape)
    }
  }, [layers])
  return (
    <div className={'map-viewport ' + (expanded ? 'map-expanded' : '')}>
      <div
        ref={host}
        className="map-canvas"
        role="region"
        aria-label={assets[0]?.gustLabel ? 'Review map' : 'Interactive asset exposure map'}
      />
      <div className="map-style-control" ref={groupControl}>
        <button
          className="map-style-toggle"
          onClick={() => setLayers(!layers)}
          aria-expanded={layers}
          aria-label={styleName + ' map layers'}
        >
          <Layers3 size={14} />
          {styleName}
          <ChevronDown size={12} />
        </button>
        {layers && (
          <div className="layer-options">
            <strong>Map layers</strong>
            {basemapInfo && (
              <button onClick={() => setUtilityLayer(!utilityLayer)} aria-pressed={utilityLayer}>
                <span>Utility basemap</span>
                <span>{utilityLayer && <Check size={13} />}</span>
              </button>
            )}
            <button
              disabled={useUtility || !mapState.local}
              onClick={() => setTerrain(!terrain)}
              aria-pressed={terrain}
            >
              <span>Terrain relief</span>
              <span>{terrain && <Check size={13} />}</span>
            </button>
            <button
              disabled={useUtility || !mapState.local}
              onClick={() => setLabels(!labels)}
              aria-pressed={labels}
            >
              <span>Place labels</span>
              <span>{labels && <Check size={13} />}</span>
            </button>
            <small>
              {useUtility ? basemapInfo?.name : 'Detailed relief covers central Washington.'}
            </small>
          </div>
        )}
      </div>
      <div className="map-controls">
        <button
          aria-label="Fit map to assets"
          title="Fit to assets"
          onClick={() => fitRef.current()}
        >
          <Crosshair size={17} />
        </button>
        <div>
          <button
            aria-label="Zoom in"
            disabled={mapState.zoom >= maxZoom}
            onClick={() => mapRef.current?.zoomIn()}
          >
            <Plus size={17} />
          </button>
          <button
            aria-label="Zoom out"
            disabled={mapState.zoom <= 1}
            onClick={() => mapRef.current?.zoomOut()}
          >
            <Minus size={17} />
          </button>
        </div>
      </div>
      <span className="map-credit">
        {error ? 'Background unavailable · ' : ''}
        {useUtility
          ? basemapInfo?.credit || basemapInfo?.name
          : mapState.local
            ? 'USGS · Census · Mapzen'
            : 'Natural Earth · world reference'}
      </span>
    </div>
  )
}
