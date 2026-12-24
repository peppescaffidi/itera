import { describe, expect, it, vi, beforeEach } from "vitest";
import {
  GTA6_DARK_STYLE_URL,
  MAP_PERSPECTIVE_STORAGE_KEY,
  MAP_STYLE_STORAGE_KEY,
  MAPS_2D_STYLE_URL,
  applyGta6MapStyle,
  applyMaps2dStyle,
  buildNavigationUrl,
  createGeoJsonCircle,
  formatDistance,
  getMapStyleUrl,
  getStoredMapPerspective,
  getStoredMapStyleMode,
  groupTasksIntoMissionClusters,
  haversineMeters,
  setStoredMapPerspective,
  setStoredMapStyleMode,
} from "@/lib/map-utils";
import type { PendingVisitItemOut, TaskOut } from "@/lib/types";

function makeTask(overrides: Partial<TaskOut> = {}): TaskOut {
  return {
    id: "t-1",
    title: "Task di test",
    description: null,
    status: "active",
    priority: 3,
    due_date: null,
    due_time: null,
    estimated_minutes: null,
    area_id: null,
    project_id: null,
    goal_id: null,
    area_name: null,
    project_name: null,
    postpone_count: 0,
    completed_at: null,
    created_at: "2026-12-01T10:00:00Z",
    updated_at: "2026-12-01T10:00:00Z",
    ...overrides,
  };
}

function makePendingVisit(
  overrides: Partial<PendingVisitItemOut> = {}
): PendingVisitItemOut {
  return {
    visit_id: "v-1",
    task_id: "t-1",
    task_title: "Task di test",
    task_status: "active",
    task_priority: 2,
    task_due_date: null,
    area_id: null,
    area_name: null,
    project_id: null,
    project_name: null,
    goal_id: null,
    goal_title: null,
    arrived_at: "2026-12-14T10:00:00Z",
    departed_at: null,
    dwell_seconds: 300,
    min_distance_meters: 15,
    source: "owntracks",
    ...overrides,
  };
}

describe("map-utils", () => {
  describe("haversineMeters", () => {
    it("returns 0 for identical coordinates", () => {
      expect(haversineMeters(38.09, 14.68, 38.09, 14.68)).toBe(0);
    });

    it("computes accurate great-circle distance in meters", () => {
      // ~111.19 km per degree of latitude
      const meters = haversineMeters(38.0, 14.0, 39.0, 14.0);
      expect(meters).toBeGreaterThan(110_900);
      expect(meters).toBeLessThan(111_500);
    });
  });

  describe("formatDistance", () => {
    it("formats distances under 1km in rounded meters and >= 1km in km with 1 decimal", () => {
      expect(formatDistance(0)).toBe("0 m");
      expect(formatDistance(180.4)).toBe("180 m");
      expect(formatDistance(999)).toBe("999 m");
      expect(formatDistance(1000)).toBe("1.0 km");
      expect(formatDistance(1420)).toBe("1.4 km");
    });
  });

  describe("createGeoJsonCircle", () => {
    it("creates a closed GeoJSON Polygon ring with geodesic radius", () => {
      const centerLng = 14.68;
      const centerLat = 38.09;
      const radiusMeters = 200;
      const polygon = createGeoJsonCircle(centerLng, centerLat, radiusMeters, 48);

      expect(polygon.type).toBe("Polygon");
      expect(polygon.coordinates).toHaveLength(1);
      const ring = polygon.coordinates[0];
      expect(ring).toHaveLength(49);
      expect(ring[0]).toEqual(ring[ring.length - 1]);

      for (const [lng, lat] of ring) {
        const dist = haversineMeters(centerLat, centerLng, lat, lng);
        expect(Math.abs(dist - radiusMeters)).toBeLessThan(1);
      }
    });
  });

  describe("groupTasksIntoMissionClusters", () => {
    it("ignores unlocated, done, and archived tasks", () => {
      const tasks = [
        makeTask({ id: "t-unlocated", resolved_location: null }),
        makeTask({
          id: "t-done",
          status: "done",
          resolved_location: {
            label: "Comune",
            address: null,
            latitude: 38.09,
            longitude: 14.68,
            radius_meters: 150,
            monogram: "C",
            color: "#ec4899",
            place_id: "pl-1",
            is_saved_place: true,
          },
        }),
        makeTask({
          id: "t-archived",
          status: "archived",
          resolved_location: {
            label: "Ufficio",
            address: null,
            latitude: 38.1,
            longitude: 14.7,
            radius_meters: 150,
            monogram: "U",
            color: "#06b6d4",
            place_id: "pl-2",
            is_saved_place: true,
          },
        }),
      ];

      const clusters = groupTasksIntoMissionClusters(tasks, new Map());
      expect(clusters).toEqual([]);
    });

    it("groups saved place tasks by place_id and ad-hoc tasks by rounded coords + label", () => {
      const tasks = [
        makeTask({
          id: "t-p1",
          title: "Consegna urgente",
          priority: 1,
          due_date: "2026-12-15",
          place_id: "pl-comune",
          resolved_location: {
            label: "Comune di Torrenova",
            address: "Via Nazionale",
            latitude: 38.091,
            longitude: 14.681,
            radius_meters: 150,
            monogram: "C",
            color: "#3b82f6",
            place_id: "pl-comune",
            is_saved_place: true,
          },
        }),
        makeTask({
          id: "t-p3",
          title: "Ritira modulo",
          priority: 3,
          due_date: "2026-12-14",
          place_id: "pl-comune",
          resolved_location: {
            label: "Comune di Torrenova",
            address: "Via Nazionale",
            latitude: 38.091,
            longitude: 14.681,
            radius_meters: 300,
            monogram: "C",
            color: "#3b82f6",
            place_id: "pl-comune",
            is_saved_place: true,
          },
        }),
        makeTask({
          id: "t-adhoc-1",
          title: "Spesa 1",
          priority: 4,
          resolved_location: {
            label: "Supermercato",
            address: "Corso Roma 1",
            latitude: 38.10001,
            longitude: 14.70002,
            radius_meters: 120,
            monogram: "S",
            color: null,
            place_id: null,
            is_saved_place: false,
          },
        }),
        makeTask({
          id: "t-adhoc-2",
          title: "Spesa 2",
          priority: 2,
          resolved_location: {
            label: "Supermercato",
            address: "Corso Roma 1",
            latitude: 38.10004,
            longitude: 14.70003,
            radius_meters: 180,
            monogram: "S",
            color: null,
            place_id: null,
            is_saved_place: false,
          },
        }),
      ];

      const pendingMap = new Map<string, PendingVisitItemOut>([
        ["t-p3", makePendingVisit({ task_id: "t-p3", visit_id: "v-1" })],
      ]);

      const clusters = groupTasksIntoMissionClusters(tasks, pendingMap);
      expect(clusters).toHaveLength(2);

      const comune = clusters.find((c) => c.placeId === "pl-comune");
      expect(comune).toBeDefined();
      expect(comune!.monogram).toBe("C");
      expect(comune!.radiusMeters).toBe(300);
      expect(comune!.hasPendingVisit).toBe(true);
      expect(comune!.highestPriority).toBe(1);
      expect(comune!.tasks.map((t) => t.id)).toEqual(["t-p1", "t-p3"]);

      const adhoc = clusters.find((c) => c.placeId === null);
      expect(adhoc).toBeDefined();
      expect(adhoc!.label).toBe("Supermercato");
      expect(adhoc!.color).toBe("#ec4899");
      expect(adhoc!.radiusMeters).toBe(180);
      expect(adhoc!.hasPendingVisit).toBe(false);
      expect(adhoc!.highestPriority).toBe(2);
      expect(adhoc!.tasks.map((t) => t.id)).toEqual(["t-adhoc-2", "t-adhoc-1"]);
    });

    it("highlights cluster color as #ec4899 when any task is P1 and no explicit custom color overrides", () => {
      const tasks = [
        makeTask({
          id: "t-1",
          priority: 1,
          resolved_location: {
            label: "Posta",
            address: null,
            latitude: 38.1,
            longitude: 14.7,
            radius_meters: 150,
            monogram: "P",
            color: null,
            place_id: null,
            is_saved_place: false,
          },
        }),
      ];

      const clusters = groupTasksIntoMissionClusters(tasks, new Map());
      expect(clusters[0].color).toBe("#ec4899");
      expect(clusters[0].highestPriority).toBe(1);
    });
  });

  describe("buildNavigationUrl", () => {
    it("returns universal Google Maps directions URL", () => {
      expect(buildNavigationUrl(38.09123, 14.68456, "Comune")).toBe(
        "https://www.google.com/maps/dir/?api=1&destination=38.09123,14.68456"
      );
    });
  });

  describe("applyGta6MapStyle", () => {
    it("restyles known dark vector layers and ignores paint errors safely", () => {
      const setPaintProperty = vi.fn((layerId: string) => {
        if (layerId === "broken-layer") {
          throw new Error("Unsupported property");
        }
      });
      const fakeMap = {
        getStyle: () => ({
          layers: [
            { id: "background", type: "background" },
            { id: "water", type: "fill" },
            { id: "park", type: "fill" },
            { id: "road_primary", type: "line" },
            { id: "broken-layer", type: "fill" },
          ],
        }),
        setPaintProperty,
      };

      expect(() => applyGta6MapStyle(fakeMap as never)).not.toThrow();
      expect(setPaintProperty).toHaveBeenCalledWith(
        "background",
        "background-color",
        "#14182e"
      );
      expect(setPaintProperty).toHaveBeenCalledWith(
        "water",
        "fill-color",
        "#0b1026"
      );
      expect(setPaintProperty).toHaveBeenCalledWith(
        "park",
        "fill-color",
        "#133a3d"
      );
    });
  });

  describe("map style URLs and applyMaps2dStyle", () => {
    it("exports expected style URLs and resolves URL by MapStyleMode", () => {
      expect(MAPS_2D_STYLE_URL).toBe(
        "https://tiles.openfreemap.org/styles/liberty"
      );
      expect(GTA6_DARK_STYLE_URL).toBe(
        "https://basemaps.cartocdn.com/gl/dark-matter-gl-style/style.json"
      );
      expect(getMapStyleUrl("maps")).toBe(MAPS_2D_STYLE_URL);
      expect(getMapStyleUrl("gta6")).toBe(GTA6_DARK_STYLE_URL);
    });

    it("applies light Google-Maps-like tweaks while keeping symbol labels and roads untouched and ignoring errors", () => {
      const setPaintProperty = vi.fn((layerId: string) => {
        if (layerId === "water-broken") {
          throw new Error("Unsupported property");
        }
      });
      const fakeMap = {
        getStyle: () => ({
          layers: [
            { id: "background", type: "background" },
            { id: "water", type: "fill" },
            { id: "water-broken", type: "fill" },
            { id: "park", type: "fill" },
            { id: "road_primary", type: "line" },
            { id: "poi_label", type: "symbol" },
            { id: "building_3d", type: "fill-extrusion" },
          ],
        }),
        setPaintProperty,
      };

      expect(() => applyMaps2dStyle(fakeMap as never)).not.toThrow();
      expect(setPaintProperty).toHaveBeenCalledWith(
        "background",
        "background-color",
        expect.any(String)
      );
      expect(setPaintProperty).toHaveBeenCalledWith(
        "water",
        "fill-color",
        expect.any(String)
      );
      expect(setPaintProperty).toHaveBeenCalledWith(
        "park",
        "fill-color",
        expect.any(String)
      );
      expect(setPaintProperty).not.toHaveBeenCalledWith(
        "road_primary",
        expect.anything(),
        expect.anything()
      );
      expect(setPaintProperty).not.toHaveBeenCalledWith(
        "poi_label",
        expect.anything(),
        expect.anything()
      );
      expect(setPaintProperty).not.toHaveBeenCalledWith(
        "building_3d",
        expect.anything(),
        expect.anything()
      );

      // Also handle undefined style safely
      expect(() =>
        applyMaps2dStyle({
          getStyle: () => undefined,
          setPaintProperty: vi.fn(),
        } as never)
      ).not.toThrow();
    });
  });

  describe("map preference storage helpers", () => {
    beforeEach(() => {
      localStorage.clear();
    });

    it("defaults to maps style and 2d perspective and ignores invalid stored values", () => {
      expect(getStoredMapStyleMode()).toBe("maps");
      expect(getStoredMapPerspective()).toBe("2d");

      localStorage.setItem(MAP_STYLE_STORAGE_KEY, "invalid-style");
      localStorage.setItem(MAP_PERSPECTIVE_STORAGE_KEY, "99d");
      expect(getStoredMapStyleMode()).toBe("maps");
      expect(getStoredMapPerspective()).toBe("2d");
    });

    it("persists and restores valid style mode and perspective in localStorage", () => {
      setStoredMapStyleMode("gta6");
      setStoredMapPerspective("3d");
      expect(localStorage.getItem(MAP_STYLE_STORAGE_KEY)).toBe("gta6");
      expect(localStorage.getItem(MAP_PERSPECTIVE_STORAGE_KEY)).toBe("3d");
      expect(getStoredMapStyleMode()).toBe("gta6");
      expect(getStoredMapPerspective()).toBe("3d");

      setStoredMapStyleMode("maps");
      setStoredMapPerspective("2d");
      expect(getStoredMapStyleMode()).toBe("maps");
      expect(getStoredMapPerspective()).toBe("2d");
    });

    it("handles localStorage errors gracefully", () => {
      const getItemSpy = vi
        .spyOn(Storage.prototype, "getItem")
        .mockImplementation(() => {
          throw new Error("Blocked");
        });
      const setItemSpy = vi
        .spyOn(Storage.prototype, "setItem")
        .mockImplementation(() => {
          throw new Error("QuotaExceeded");
        });

      expect(getStoredMapStyleMode()).toBe("maps");
      expect(getStoredMapPerspective()).toBe("2d");
      expect(() => setStoredMapStyleMode("gta6")).not.toThrow();
      expect(() => setStoredMapPerspective("3d")).not.toThrow();

      getItemSpy.mockRestore();
      setItemSpy.mockRestore();
    });
  });
});
