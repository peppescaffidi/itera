import type { AllPaintProperties, Map as MapLibreMap } from "maplibre-gl";
import type { PendingVisitItemOut, Priority, TaskOut } from "./types";

const EARTH_RADIUS_METERS = 6_371_000;
const DEFAULT_MISSION_COLOR = "#ec4899";

export type MapStyleMode = "maps" | "gta6";
export type MapPerspective = "2d" | "3d";

export const MAPS_2D_STYLE_URL =
  "https://tiles.openfreemap.org/styles/liberty";
export const GTA6_DARK_STYLE_URL =
  "https://basemaps.cartocdn.com/gl/dark-matter-gl-style/style.json";

export const MAP_STYLE_STORAGE_KEY = "gtd_map_style_mode";
export const MAP_PERSPECTIVE_STORAGE_KEY = "gtd_map_perspective";

export interface GeoJsonPolygon {
  type: "Polygon";
  coordinates: Array<Array<[number, number]>>;
}

export interface MissionCluster {
  key: string;
  placeId: string | null;
  label: string;
  address: string | null;
  latitude: number;
  longitude: number;
  radiusMeters: number;
  monogram: string;
  color: string;
  isSavedPlace: boolean;
  hasPendingVisit: boolean;
  pendingVisitCount: number;
  highestPriority: Priority;
  areaIds: string[];
  tasks: TaskOut[];
}

function toRadians(deg: number): number {
  return (deg * Math.PI) / 180;
}

function toDegrees(rad: number): number {
  return (rad * 180) / Math.PI;
}

function fallbackMonogram(label: string): string {
  const normalized = label.normalize("NFKD").replace(/[\u0300-\u036f]/g, "");
  for (const ch of normalized) {
    if (/[a-zA-Z]/.test(ch)) return ch.toUpperCase();
  }
  for (const ch of normalized) {
    if (/[0-9]/.test(ch)) return ch;
  }
  return "M";
}

function compareMissionTasks(a: TaskOut, b: TaskOut): number {
  if (a.priority !== b.priority) {
    return a.priority - b.priority;
  }
  if (a.due_date !== b.due_date) {
    if (!a.due_date) return 1;
    if (!b.due_date) return -1;
    return a.due_date.localeCompare(b.due_date);
  }
  if (a.due_time !== b.due_time) {
    if (!a.due_time) return 1;
    if (!b.due_time) return -1;
    return a.due_time.localeCompare(b.due_time);
  }
  return a.title.localeCompare(b.title);
}

/**
 * Calculate great-circle distance in meters between two WGS84 coordinates.
 */
export function haversineMeters(
  lat1: number,
  lng1: number,
  lat2: number,
  lng2: number
): number {
  const phi1 = toRadians(lat1);
  const phi2 = toRadians(lat2);
  const dPhi = toRadians(lat2 - lat1);
  const dLambda = toRadians(lng2 - lng1);

  const a =
    Math.sin(dPhi / 2) * Math.sin(dPhi / 2) +
    Math.cos(phi1) *
      Math.cos(phi2) *
      Math.sin(dLambda / 2) *
      Math.sin(dLambda / 2);

  const c = 2 * Math.atan2(Math.sqrt(a), Math.sqrt(Math.max(0, 1 - a)));
  return EARTH_RADIUS_METERS * c;
}

/**
 * Format a distance in meters into human-readable Italian/SI units ("180 m", "1.4 km").
 */
export function formatDistance(meters: number): string {
  const clamped = Math.max(0, meters);
  if (clamped < 1000) {
    return `${Math.round(clamped)} m`;
  }
  return `${(clamped / 1000).toFixed(1)} km`;
}

/**
 * Generate a closed geodesic GeoJSON Polygon ring in real meters for MapLibre zone layers.
 */
export function createGeoJsonCircle(
  lng: number,
  lat: number,
  radiusMeters: number,
  steps = 48
): GeoJsonPolygon {
  const safeSteps = Math.max(8, steps);
  const latRad = toRadians(lat);
  const lngRad = toRadians(lng);
  const angularDistance = Math.max(1, radiusMeters) / EARTH_RADIUS_METERS;
  const ring: Array<[number, number]> = [];

  for (let i = 0; i < safeSteps; i += 1) {
    const bearing = (2 * Math.PI * i) / safeSteps;
    const destLat = Math.asin(
      Math.sin(latRad) * Math.cos(angularDistance) +
        Math.cos(latRad) * Math.sin(angularDistance) * Math.cos(bearing)
    );
    const destLng =
      lngRad +
      Math.atan2(
        Math.sin(bearing) * Math.sin(angularDistance) * Math.cos(latRad),
        Math.cos(angularDistance) - Math.sin(latRad) * Math.sin(destLat)
      );
    ring.push([toDegrees(destLng), toDegrees(destLat)]);
  }

  ring.push([ring[0][0], ring[0][1]]);
  return {
    type: "Polygon",
    coordinates: [ring],
  };
}

/**
 * Group open geolocated tasks into GTA mission clusters by saved place_id or rounded ad-hoc coordinates.
 */
export function groupTasksIntoMissionClusters(
  tasks: TaskOut[],
  pendingVisitMap: Map<string, PendingVisitItemOut>
): MissionCluster[] {
  const buckets = new Map<
    string,
    {
      key: string;
      placeId: string | null;
      label: string;
      address: string | null;
      latitude: number;
      longitude: number;
      radiusMeters: number;
      monogram: string;
      explicitColor: string | null;
      isSavedPlace: boolean;
      hasPendingVisit: boolean;
      pendingVisitCount: number;
      highestPriority: Priority;
      areaIds: Set<string>;
      tasks: TaskOut[];
    }
  >();

  for (const task of tasks) {
    if (task.status === "done" || task.status === "archived") continue;
    const loc = task.resolved_location;
    if (!loc) continue;

    const placeId = loc.place_id ?? task.place_id ?? null;
    const normalizedLabel = (loc.label || task.title).trim();
    const key = placeId
      ? `place:${placeId}`
      : `adhoc:${loc.latitude.toFixed(4)},${loc.longitude.toFixed(4)}:${normalizedLabel.toLowerCase()}`;

    const hasPending = pendingVisitMap.has(task.id);
    const existing = buckets.get(key);

    if (!existing) {
      const areaIds = new Set<string>();
      if (task.area_id) areaIds.add(task.area_id);

      buckets.set(key, {
        key,
        placeId,
        label: normalizedLabel || "Luogo",
        address: loc.address ?? null,
        latitude: loc.latitude,
        longitude: loc.longitude,
        radiusMeters: loc.radius_meters || 150,
        monogram: loc.monogram?.trim() || fallbackMonogram(normalizedLabel),
        explicitColor: loc.color || null,
        isSavedPlace: loc.is_saved_place,
        hasPendingVisit: hasPending,
        pendingVisitCount: hasPending ? 1 : 0,
        highestPriority: task.priority,
        areaIds,
        tasks: [task],
      });
    } else {
      existing.tasks.push(task);
      existing.radiusMeters = Math.max(
        existing.radiusMeters,
        loc.radius_meters || 150
      );
      if (!existing.address && loc.address) {
        existing.address = loc.address;
      }
      if (!existing.explicitColor && loc.color) {
        existing.explicitColor = loc.color;
      }
      if (hasPending) {
        existing.hasPendingVisit = true;
        existing.pendingVisitCount += 1;
      }
      if (task.priority < existing.highestPriority) {
        existing.highestPriority = task.priority;
      }
      if (task.area_id) {
        existing.areaIds.add(task.area_id);
      }
    }
  }

  const clusters: MissionCluster[] = [];
  for (const bucket of buckets.values()) {
    const sortedTasks = [...bucket.tasks].sort(compareMissionTasks);
    const color = bucket.explicitColor || DEFAULT_MISSION_COLOR;

    clusters.push({
      key: bucket.key,
      placeId: bucket.placeId,
      label: bucket.label,
      address: bucket.address,
      latitude: bucket.latitude,
      longitude: bucket.longitude,
      radiusMeters: bucket.radiusMeters,
      monogram: bucket.monogram,
      color,
      isSavedPlace: bucket.isSavedPlace,
      hasPendingVisit: bucket.hasPendingVisit,
      pendingVisitCount: bucket.pendingVisitCount,
      highestPriority: bucket.highestPriority,
      areaIds: Array.from(bucket.areaIds),
      tasks: sortedTasks,
    });
  }

  return clusters.sort((a, b) => {
    if (a.hasPendingVisit !== b.hasPendingVisit) {
      return a.hasPendingVisit ? -1 : 1;
    }
    if (a.highestPriority !== b.highestPriority) {
      return a.highestPriority - b.highestPriority;
    }
    return a.label.localeCompare(b.label);
  });
}

/**
 * Build a universal external directions URL (Google Maps, opens native maps app on mobile).
 */
export function buildNavigationUrl(
  lat: number,
  lng: number,
  // eslint-disable-next-line @typescript-eslint/no-unused-vars
  _label?: string
): string {
  return `https://www.google.com/maps/dir/?api=1&destination=${lat},${lng}`;
}

function readStoredOption<T extends string>(
  key: string,
  allowed: readonly T[],
  fallback: T
): T {
  if (typeof window === "undefined") return fallback;
  try {
    const value = window.localStorage.getItem(key);
    return allowed.includes(value as T) ? (value as T) : fallback;
  } catch {
    return fallback;
  }
}

function writeStoredOption(key: string, value: string): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(key, value);
  } catch {
    // Ignore storage quota or private browsing restrictions
  }
}

/**
 * Read persisted basemap style preference safely (SSR/jsdom compatible).
 */
export function getStoredMapStyleMode(): MapStyleMode {
  return readStoredOption(MAP_STYLE_STORAGE_KEY, ["maps", "gta6"], "maps");
}

/**
 * Persist basemap style preference in localStorage safely.
 */
export function setStoredMapStyleMode(mode: MapStyleMode): void {
  writeStoredOption(MAP_STYLE_STORAGE_KEY, mode);
}

/**
 * Read persisted camera perspective ("2d" | "3d") safely.
 */
export function getStoredMapPerspective(): MapPerspective {
  return readStoredOption(MAP_PERSPECTIVE_STORAGE_KEY, ["2d", "3d"], "2d");
}

/**
 * Persist camera perspective ("2d" | "3d") in localStorage safely.
 */
export function setStoredMapPerspective(perspective: MapPerspective): void {
  writeStoredOption(MAP_PERSPECTIVE_STORAGE_KEY, perspective);
}

/**
 * Resolve the MapLibre style URL for the requested basemap mode.
 */
export function getMapStyleUrl(mode: MapStyleMode): string {
  return mode === "gta6" ? GTA6_DARK_STYLE_URL : MAPS_2D_STYLE_URL;
}

function safeSetPaint<K extends keyof AllPaintProperties>(
  map: MapLibreMap,
  layerId: string,
  property: K,
  value: AllPaintProperties[K]
): void {
  try {
    map.setPaintProperty(layerId, property, value);
  } catch {
    // Ignore layers or paint properties unsupported by the loaded basemap style
  }
}

/**
 * Apply subtle Google-Maps-like tone tweaks on OpenFreeMap Liberty while keeping
 * road shields, street labels, POI icons, and 3D building extrusions untouched.
 */
export function applyMaps2dStyle(map: MapLibreMap): void {
  const layers = map.getStyle?.()?.layers ?? [];

  for (const layer of layers) {
    const id = layer.id.toLowerCase();
    const type = layer.type;

    if (type === "background") {
      safeSetPaint(map, layer.id, "background-color", "#f5f3ef");
      continue;
    }

    if (id.includes("water") && type === "fill") {
      safeSetPaint(map, layer.id, "fill-color", "#9fd0f8");
      continue;
    }

    if (
      (id.includes("park") ||
        id.includes("wood") ||
        id.includes("forest") ||
        id.includes("grass")) &&
      type === "fill"
    ) {
      safeSetPaint(map, layer.id, "fill-color", "#cbe8ba");
    }
  }
}

/**
 * Restyle CARTO Dark Matter vector layers into a GTA 6 dark-neon tactical aesthetic.
 */
export function applyGta6MapStyle(map: MapLibreMap): void {
  const layers = map.getStyle?.()?.layers ?? [];

  for (const layer of layers) {
    const id = layer.id.toLowerCase();
    const type = layer.type;

    if (type === "background") {
      safeSetPaint(map, layer.id, "background-color", "#14182e");
      continue;
    }

    if (id.includes("water") && (type === "fill" || type === "line")) {
      if (type === "fill") {
        safeSetPaint(map, layer.id, "fill-color", "#0b1026");
      } else {
        safeSetPaint(map, layer.id, "line-color", "#1e2a5e");
      }
      continue;
    }

    if (
      (id.includes("park") ||
        id.includes("green") ||
        id.includes("landcover") ||
        id.includes("wood") ||
        id.includes("forest")) &&
      type === "fill"
    ) {
      safeSetPaint(map, layer.id, "fill-color", "#133a3d");
      safeSetPaint(map, layer.id, "fill-opacity", 0.55);
      continue;
    }

    if (
      (id.includes("landuse") || id.includes("residential")) &&
      type === "fill"
    ) {
      safeSetPaint(map, layer.id, "fill-color", "#181e3a");
      continue;
    }

    if (id.includes("building") && type === "fill") {
      safeSetPaint(map, layer.id, "fill-color", "#1b2242");
      safeSetPaint(map, layer.id, "fill-outline-color", "#2b376b");
      continue;
    }

    if (
      (id.includes("road") ||
        id.includes("highway") ||
        id.includes("street") ||
        id.includes("motorway") ||
        id.includes("trunk") ||
        id.includes("primary") ||
        id.includes("secondary") ||
        id.includes("path") ||
        id.includes("bridge") ||
        id.includes("tunnel")) &&
      type === "line"
    ) {
      if (id.includes("motorway") || id.includes("trunk")) {
        safeSetPaint(map, layer.id, "line-color", "#7c8cf8");
      } else if (id.includes("primary") || id.includes("secondary")) {
        safeSetPaint(map, layer.id, "line-color", "#5eead4");
        safeSetPaint(map, layer.id, "line-opacity", 0.55);
      } else {
        safeSetPaint(map, layer.id, "line-color", "#cbd5e1");
        safeSetPaint(map, layer.id, "line-opacity", 0.22);
      }
      continue;
    }

    if (id.includes("boundary") && type === "line") {
      safeSetPaint(map, layer.id, "line-color", "#a855f7");
      safeSetPaint(map, layer.id, "line-opacity", 0.35);
      continue;
    }

    if (type === "symbol") {
      safeSetPaint(map, layer.id, "text-color", "#cbd5e1");
      safeSetPaint(map, layer.id, "text-halo-color", "#0b1026");
      safeSetPaint(map, layer.id, "text-halo-width", 1.5);
    }
  }
}
