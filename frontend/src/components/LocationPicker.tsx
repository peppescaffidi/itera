"use client";

import React, { useEffect, useMemo, useState } from "react";
import {
  BookmarkPlus,
  Loader2,
  MapPin,
  Navigation,
  Search,
  Settings2,
  X,
} from "lucide-react";
import { api } from "@/lib/api";
import { useCreatePlace, usePlaces } from "@/lib/hooks";
import type {
  PlaceOut,
  PlaceSearchResultOut,
  PlaceSummaryOut,
  TaskOut,
  TaskUpdateIn,
} from "@/lib/types";
import { useToast } from "./Providers";

export interface LocationPickerValue {
  place_id: string | null;
  location_name: string | null;
  location_address: string | null;
  location_lat: number | null;
  location_lng: number | null;
  location_radius_meters: number | null;
  location_monogram: string | null;
}

export const EMPTY_LOCATION_VALUE: LocationPickerValue = {
  place_id: null,
  location_name: null,
  location_address: null,
  location_lat: null,
  location_lng: null,
  location_radius_meters: null,
  location_monogram: null,
};

const RADIUS_PRESETS = [50, 150, 300, 500] as const;

export function deriveMonogram(name: string): string {
  const normalized = name.normalize("NFKD").replace(/[\u0300-\u036f]/g, "");
  for (const ch of normalized) {
    if (/[a-zA-Z]/.test(ch)) return ch.toUpperCase();
  }
  for (const ch of normalized) {
    if (/[0-9]/.test(ch)) return ch;
  }
  return "L";
}

export function taskToLocationValue(task: TaskOut): LocationPickerValue {
  if (task.place_id) {
    return {
      place_id: task.place_id,
      location_name: task.location_name ?? null,
      location_address: task.location_address ?? null,
      location_lat: task.location_lat ?? null,
      location_lng: task.location_lng ?? null,
      location_radius_meters:
        task.location_radius_meters ??
        task.place?.radius_meters ??
        task.resolved_location?.radius_meters ??
        150,
      location_monogram:
        task.location_monogram ??
        task.place?.monogram ??
        task.resolved_location?.monogram ??
        "",
    };
  }

  if (
    task.location_lat !== null &&
    task.location_lat !== undefined &&
    task.location_lng !== null &&
    task.location_lng !== undefined
  ) {
    const label =
      task.location_name ??
      task.resolved_location?.label ??
      task.location_address ??
      "";
    return {
      place_id: null,
      location_name: task.location_name ?? task.resolved_location?.label ?? null,
      location_address: task.location_address ?? null,
      location_lat: task.location_lat,
      location_lng: task.location_lng,
      location_radius_meters:
        task.location_radius_meters ??
        task.resolved_location?.radius_meters ??
        150,
      location_monogram:
        task.location_monogram ??
        task.resolved_location?.monogram ??
        deriveMonogram(label || "L"),
    };
  }

  return EMPTY_LOCATION_VALUE;
}

export function hasActiveLocation(val: LocationPickerValue): boolean {
  return Boolean(
    val.place_id || (val.location_lat !== null && val.location_lng !== null)
  );
}

export function buildTaskLocationPayload(
  value: LocationPickerValue,
  places: PlaceOut[],
  fallbackPlace?: PlaceSummaryOut | null
): Partial<TaskUpdateIn> {
  if (!hasActiveLocation(value)) {
    return {
      place_id: null,
      location_name: null,
      location_address: null,
      location_lat: null,
      location_lng: null,
      location_radius_meters: null,
      location_monogram: null,
    };
  }

  if (value.place_id) {
    const matched =
      places.find((p) => p.id === value.place_id) ?? fallbackPlace ?? null;
    const cleanMono = value.location_monogram?.trim() || null;
    const monogramOverride =
      cleanMono && cleanMono !== matched?.monogram ? cleanMono : null;
    const radiusOverride =
      value.location_radius_meters &&
      value.location_radius_meters !== matched?.radius_meters
        ? value.location_radius_meters
        : null;

    return {
      place_id: value.place_id,
      location_name: null,
      location_address: null,
      location_lat: null,
      location_lng: null,
      location_radius_meters: radiusOverride,
      location_monogram: monogramOverride,
    };
  }

  return {
    place_id: null,
    location_name: value.location_name?.trim() || null,
    location_address: value.location_address?.trim() || null,
    location_lat: value.location_lat,
    location_lng: value.location_lng,
    location_radius_meters: value.location_radius_meters ?? 150,
    location_monogram: value.location_monogram?.trim() || null,
  };
}

interface LocationPickerProps {
  value: LocationPickerValue;
  onChange: (next: LocationPickerValue) => void;
  defaultAreaId?: string | null;
  fallbackPlace?: PlaceSummaryOut | null;
  onManagePlaces?: () => void;
}

export function LocationPicker({
  value,
  onChange,
  defaultAreaId = null,
  fallbackPlace = null,
  onManagePlaces,
}: LocationPickerProps) {
  const { data: places = [] } = usePlaces();
  const createPlace = useCreatePlace();
  const { showToast } = useToast();

  const [tab, setTab] = useState<"saved" | "search">("saved");
  const [searchQuery, setSearchQuery] = useState("");
  const [searchResults, setSearchResults] = useState<PlaceSearchResultOut[]>([]);
  const [searchProvider, setSearchProvider] = useState<string | null>(null);
  const [searching, setSearching] = useState(false);
  const [searchError, setSearchError] = useState<string | null>(null);

  const selectedPlace = useMemo(() => {
    if (!value.place_id) return null;
    return (
      places.find((p) => p.id === value.place_id) ?? fallbackPlace ?? null
    );
  }, [places, value.place_id, fallbackPlace]);

  const active = hasActiveLocation(value);

  useEffect(() => {
    if (tab !== "search") return;
    const q = searchQuery.trim();
    if (q.length < 2) {
      setSearchResults([]);
      setSearchError(null);
      setSearching(false);
      return;
    }

    let cancelled = false;
    setSearching(true);
    setSearchError(null);

    const timer = setTimeout(async () => {
      try {
        const res = await api.searchLocations(q);
        if (!cancelled) {
          setSearchResults(res.results);
          setSearchProvider(res.provider);
        }
      } catch (err) {
        if (!cancelled) {
          setSearchError(
            err instanceof Error ? err.message : "Errore durante la ricerca"
          );
          setSearchResults([]);
        }
      } finally {
        if (!cancelled) setSearching(false);
      }
    }, 250);

    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [tab, searchQuery]);

  const handleSelectSavedPlace = (place: PlaceOut) => {
    onChange({
      place_id: place.id,
      location_name: null,
      location_address: null,
      location_lat: null,
      location_lng: null,
      location_radius_meters: place.radius_meters,
      location_monogram: place.monogram,
    });
  };

  const handleUseAdHoc = (item: PlaceSearchResultOut) => {
    onChange({
      place_id: null,
      location_name: item.name,
      location_address: item.address ?? null,
      location_lat: item.latitude,
      location_lng: item.longitude,
      location_radius_meters: value.location_radius_meters ?? 150,
      location_monogram: deriveMonogram(item.name),
    });
  };

  const handleSaveAndUse = async (item: PlaceSearchResultOut) => {
    try {
      const created = await createPlace.mutateAsync({
        name: item.name,
        address: item.address ?? null,
        latitude: item.latitude,
        longitude: item.longitude,
        radius_meters: value.location_radius_meters ?? 150,
        external_place_id: item.external_place_id ?? null,
        area_id: defaultAreaId ?? null,
      });
      onChange({
        place_id: created.id,
        location_name: null,
        location_address: null,
        location_lat: null,
        location_lng: null,
        location_radius_meters: created.radius_meters,
        location_monogram: created.monogram,
      });
      showToast(`Luogo "${created.name}" salvato in libreria`, "success");
      setTab("saved");
    } catch (err) {
      showToast(
        err instanceof Error
          ? err.message
          : "Impossibile salvare il luogo in libreria",
        "error"
      );
    }
  };

  const currentLabel = selectedPlace
    ? selectedPlace.name
    : value.location_name || value.location_address || "Posizione ad-hoc";
  const currentAddress = selectedPlace
    ? selectedPlace.address
    : value.location_address;
  const currentMonogram =
    value.location_monogram ||
    selectedPlace?.monogram ||
    deriveMonogram(currentLabel);
  const currentRadius =
    value.location_radius_meters ?? selectedPlace?.radius_meters ?? 150;

  return (
    <div className="space-y-3 rounded-xl border border-zinc-200 bg-zinc-50/70 p-3">
      <div className="flex items-center justify-between gap-2">
        <span className="flex items-center gap-1.5 text-xs font-medium text-zinc-700">
          <MapPin className="h-3.5 w-3.5 text-fuchsia-600" />
          Luogo / Missione
        </span>

        <div className="flex items-center gap-2">
          {onManagePlaces && (
            <button
              type="button"
              onClick={onManagePlaces}
              className="inline-flex items-center gap-1 text-[11px] font-medium text-zinc-600 hover:text-zinc-900"
            >
              <Settings2 className="h-3 w-3" />
              Gestisci luoghi
            </button>
          )}
          {active && (
            <button
              type="button"
              onClick={() => onChange(EMPTY_LOCATION_VALUE)}
              aria-label="Rimuovi luogo"
              className="inline-flex items-center gap-1 text-[11px] font-medium text-zinc-500 hover:text-red-600"
            >
              <X className="h-3 w-3" />
              Rimuovi luogo
            </button>
          )}
        </div>
      </div>

      {/* Selected Location Summary */}
      {active && (
        <div className="flex items-center justify-between gap-2 rounded-lg border border-fuchsia-200 bg-white px-3 py-2">
          <div className="flex min-w-0 items-center gap-2.5">
            <span
              className="inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-full text-xs font-bold text-white"
              style={{
                backgroundColor: selectedPlace?.color || "#ec4899",
              }}
            >
              {currentMonogram}
            </span>
            <div className="min-w-0">
              <p className="truncate text-xs font-semibold text-zinc-900">
                {currentLabel}
              </p>
              {currentAddress && (
                <p className="truncate text-[11px] text-zinc-500">
                  {currentAddress}
                </p>
              )}
            </div>
          </div>
          <span className="shrink-0 rounded-full bg-zinc-100 px-2 py-0.5 text-[10px] font-medium text-zinc-600">
            {value.place_id ? "Salvato" : "Ad-hoc"} · {currentRadius}m
          </span>
        </div>
      )}

      {/* Mode Selector */}
      <div className="grid grid-cols-2 gap-1 rounded-lg bg-zinc-200/70 p-1">
        <button
          type="button"
          onClick={() => setTab("saved")}
          aria-pressed={tab === "saved"}
          className={`rounded-md px-2.5 py-1 text-xs font-medium transition-colors ${
            tab === "saved"
              ? "bg-white text-zinc-900 shadow-xs"
              : "text-zinc-600 hover:text-zinc-900"
          }`}
        >
          Luoghi salvati
        </button>
        <button
          type="button"
          onClick={() => setTab("search")}
          aria-pressed={tab === "search"}
          className={`rounded-md px-2.5 py-1 text-xs font-medium transition-colors ${
            tab === "search"
              ? "bg-white text-zinc-900 shadow-xs"
              : "text-zinc-600 hover:text-zinc-900"
          }`}
        >
          Cerca indirizzo / POI
        </button>
      </div>

      {tab === "saved" ? (
        places.length === 0 ? (
          <div className="rounded-lg border border-dashed border-zinc-200 bg-white px-3 py-3 text-center text-xs text-zinc-500">
            Nessun luogo salvato. Cerca un indirizzo o crea un luogo in libreria.
          </div>
        ) : (
          <div className="flex max-h-40 flex-wrap gap-1.5 overflow-y-auto">
            {places.map((place) => {
              const isSelected = value.place_id === place.id;
              return (
                <button
                  key={place.id}
                  type="button"
                  onClick={() => handleSelectSavedPlace(place)}
                  aria-pressed={isSelected}
                  className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs transition-colors ${
                    isSelected
                      ? "border-fuchsia-500 bg-fuchsia-50 font-semibold text-fuchsia-950"
                      : "border-zinc-200 bg-white text-zinc-700 hover:border-zinc-300 hover:bg-zinc-50"
                  }`}
                >
                  <span
                    className="inline-flex h-4 min-w-4 items-center justify-center rounded-full px-1 text-[10px] font-bold text-white"
                    style={{ backgroundColor: place.color || "#18181b" }}
                  >
                    {place.monogram}
                  </span>
                  <span>{place.name}</span>
                  <span className="text-[10px] text-zinc-400">
                    {place.radius_meters}m
                  </span>
                </button>
              );
            })}
          </div>
        )
      ) : (
        <div className="space-y-2">
          <div className="relative">
            <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-zinc-400" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") {
                  e.preventDefault();
                }
              }}
              aria-label="Cerca indirizzo o POI"
              placeholder="Cerca indirizzo, ufficio, negozio..."
              className="w-full rounded-lg border border-zinc-200 bg-white py-1.5 pl-8 pr-3 text-xs text-zinc-900 placeholder:text-zinc-400 focus:border-zinc-400 focus:outline-none"
            />
          </div>

          {searching && (
            <div className="flex items-center gap-1.5 text-xs text-zinc-500">
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
              Ricerca in corso...
            </div>
          )}

          {searchError && (
            <p className="text-xs text-red-600">{searchError}</p>
          )}

          {searchResults.length > 0 && (
            <div className="space-y-1.5">
              {searchProvider && (
                <span className="block text-[10px] font-medium uppercase tracking-wider text-zinc-400">
                  Risultati via{" "}
                  {searchProvider === "google_places"
                    ? "Google Places"
                    : "OpenStreetMap"}
                </span>
              )}
              <ul className="max-h-48 space-y-1.5 overflow-y-auto">
                {searchResults.map((res, idx) => (
                  <li
                    key={`${res.external_place_id ?? res.name}-${idx}`}
                    className="rounded-lg border border-zinc-200 bg-white p-2 text-xs"
                  >
                    <p className="font-semibold text-zinc-900">{res.name}</p>
                    {res.address && (
                      <p className="mt-0.5 text-[11px] text-zinc-500">
                        {res.address}
                      </p>
                    )}
                    <div className="mt-2 flex flex-wrap gap-1.5">
                      <button
                        type="button"
                        onClick={() => handleUseAdHoc(res)}
                        className="inline-flex items-center gap-1 rounded-md border border-zinc-200 bg-zinc-50 px-2 py-1 text-[11px] font-medium text-zinc-700 hover:bg-zinc-100"
                      >
                        <Navigation className="h-3 w-3" />
                        Usa per questo task
                      </button>
                      <button
                        type="button"
                        disabled={createPlace.isPending}
                        onClick={() => handleSaveAndUse(res)}
                        className="inline-flex items-center gap-1 rounded-md bg-zinc-900 px-2 py-1 text-[11px] font-medium text-white hover:bg-zinc-800 disabled:opacity-50"
                      >
                        <BookmarkPlus className="h-3 w-3" />
                        Salva in Libreria e usa
                      </button>
                    </div>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}

      {/* Inline GTA Monogram & Radius Controls */}
      {active && (
        <div className="space-y-2.5 border-t border-zinc-200/80 pt-2.5">
          <div className="grid grid-cols-2 gap-2.5">
            <div>
              <label
                htmlFor="location-monogram"
                className="mb-1 block text-[11px] font-medium text-zinc-600"
              >
                Sigla GTA (1-2 caratteri)
              </label>
              <input
                id="location-monogram"
                type="text"
                maxLength={2}
                value={value.location_monogram ?? ""}
                onChange={(e) =>
                  onChange({
                    ...value,
                    location_monogram: e.target.value,
                  })
                }
                placeholder="es. C"
                className="w-full rounded-lg border border-zinc-200 bg-white px-2.5 py-1.5 text-xs font-bold text-zinc-900 focus:border-zinc-400 focus:outline-none"
              />
            </div>

            <div>
              <label
                htmlFor="location-radius"
                className="mb-1 block text-[11px] font-medium text-zinc-600"
              >
                Raggio zona (m)
              </label>
              <input
                id="location-radius"
                type="number"
                min={30}
                max={2000}
                step={10}
                value={currentRadius}
                onChange={(e) => {
                  const num = parseInt(e.target.value, 10);
                  onChange({
                    ...value,
                    location_radius_meters: Number.isFinite(num) ? num : 150,
                  });
                }}
                className="w-full rounded-lg border border-zinc-200 bg-white px-2.5 py-1.5 text-xs text-zinc-900 focus:border-zinc-400 focus:outline-none"
              />
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-1.5">
            {RADIUS_PRESETS.map((preset) => {
              const isSelected = currentRadius === preset;
              return (
                <button
                  key={preset}
                  type="button"
                  onClick={() =>
                    onChange({
                      ...value,
                      location_radius_meters: preset,
                    })
                  }
                  aria-pressed={isSelected}
                  className={`rounded-md px-2 py-0.5 text-[11px] font-medium transition-colors ${
                    isSelected
                      ? "bg-zinc-900 text-white"
                      : "border border-zinc-200 bg-white text-zinc-600 hover:bg-zinc-100"
                  }`}
                >
                  {`${preset}m`}
                </button>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}
