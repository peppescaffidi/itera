"use client";

import React, { useMemo, useState } from "react";
import {
  MapPin,
  Pencil,
  Plus,
  Search,
  Trash2,
  X,
} from "lucide-react";
import { api } from "@/lib/api";
import {
  useAreas,
  useCreatePlace,
  useDeletePlace,
  usePlaces,
  useUpdatePlace,
} from "@/lib/hooks";
import type { PlaceOut, PlaceSearchResultOut } from "@/lib/types";
import { useToast } from "./Providers";

interface PlacesManagerDrawerProps {
  open: boolean;
  onClose: () => void;
  onPlaceCreated?: (place: PlaceOut) => void;
}

const COLOR_PRESETS = [
  "#ec4899",
  "#06b6d4",
  "#10b981",
  "#3b82f6",
  "#f59e0b",
  "#a855f7",
];

export function PlacesManagerDrawer({
  open,
  onClose,
  onPlaceCreated,
}: PlacesManagerDrawerProps) {
  const [includeArchived, setIncludeArchived] = useState(false);
  const [filterText, setFilterText] = useState("");
  const [editingPlace, setEditingPlace] = useState<PlaceOut | null>(null);
  const [formOpen, setFormOpen] = useState(false);

  // Form fields
  const [name, setName] = useState("");
  const [slug, setSlug] = useState("");
  const [address, setAddress] = useState("");
  const [latitude, setLatitude] = useState("");
  const [longitude, setLongitude] = useState("");
  const [monogram, setMonogram] = useState("");
  const [radiusMeters, setRadiusMeters] = useState("150");
  const [color, setColor] = useState("#ec4899");
  const [areaId, setAreaId] = useState("");
  const [externalPlaceId, setExternalPlaceId] = useState("");

  // Geocoding helper inside form
  const [geoQuery, setGeoQuery] = useState("");
  const [geoResults, setGeoResults] = useState<PlaceSearchResultOut[]>([]);
  const [geoLoading, setGeoLoading] = useState(false);

  const { data: places = [], isLoading } = usePlaces(includeArchived);
  const { data: areas = [] } = useAreas();
  const createPlace = useCreatePlace();
  const updatePlace = useUpdatePlace();
  const deletePlace = useDeletePlace();
  const { showToast } = useToast();

  const filteredPlaces = useMemo(() => {
    const q = filterText.trim().toLowerCase();
    if (!q) return places;
    return places.filter(
      (p) =>
        p.name.toLowerCase().includes(q) ||
        p.slug.toLowerCase().includes(q) ||
        (p.address && p.address.toLowerCase().includes(q))
    );
  }, [places, filterText]);

  if (!open) return null;

  const openCreateForm = () => {
    setEditingPlace(null);
    setName("");
    setSlug("");
    setAddress("");
    setLatitude("");
    setLongitude("");
    setMonogram("");
    setRadiusMeters("150");
    setColor("#ec4899");
    setAreaId("");
    setExternalPlaceId("");
    setGeoQuery("");
    setGeoResults([]);
    setFormOpen(true);
  };

  const openEditForm = (place: PlaceOut) => {
    setEditingPlace(place);
    setName(place.name);
    setSlug(place.slug);
    setAddress(place.address ?? "");
    setLatitude(String(place.latitude));
    setLongitude(String(place.longitude));
    setMonogram(place.monogram);
    setRadiusMeters(String(place.radius_meters));
    setColor(place.color ?? "#ec4899");
    setAreaId(place.area_id ?? "");
    setExternalPlaceId(place.external_place_id ?? "");
    setGeoQuery("");
    setGeoResults([]);
    setFormOpen(true);
  };

  const handleGeoSearch = async () => {
    const q = geoQuery.trim();
    if (q.length < 2) return;
    setGeoLoading(true);
    try {
      const res = await api.searchLocations(q);
      setGeoResults(res.results);
    } catch (err) {
      showToast(
        err instanceof Error ? err.message : "Errore ricerca geocoding",
        "error"
      );
    } finally {
      setGeoLoading(false);
    }
  };

  const applyGeoResult = (res: PlaceSearchResultOut) => {
    if (!name.trim()) setName(res.name);
    if (res.address) setAddress(res.address);
    setLatitude(String(res.latitude));
    setLongitude(String(res.longitude));
    setExternalPlaceId(res.external_place_id ?? "");
    setGeoResults([]);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const lat = Number(latitude);
    const lng = Number(longitude);
    const radius = Number(radiusMeters) || 150;

    if (
      !name.trim() ||
      !latitude.trim() ||
      !longitude.trim() ||
      !Number.isFinite(lat) ||
      !Number.isFinite(lng) ||
      lat < -90 ||
      lat > 90 ||
      lng < -180 ||
      lng > 180
    ) {
      showToast("Inserisci nome, latitudine e longitudine validi", "warning");
      return;
    }

    try {
      if (editingPlace) {
        await updatePlace.mutateAsync({
          id: editingPlace.id,
          data: {
            name: name.trim(),
            slug: slug.trim() || null,
            address: address.trim() || null,
            latitude: lat,
            longitude: lng,
            radius_meters: radius,
            monogram: monogram.trim() || null,
            color: color.trim() || null,
            area_id: areaId || null,
            external_place_id: externalPlaceId.trim() || null,
          },
        });
        showToast("Luogo aggiornato", "success");
      } else {
        const created = await createPlace.mutateAsync({
          name: name.trim(),
          slug: slug.trim() || null,
          address: address.trim() || null,
          latitude: lat,
          longitude: lng,
          radius_meters: radius,
          monogram: monogram.trim() || null,
          color: color.trim() || null,
          area_id: areaId || null,
          external_place_id: externalPlaceId.trim() || null,
        });
        showToast("Luogo aggiunto alla libreria", "success");
        onPlaceCreated?.(created);
      }
      setFormOpen(false);
      setEditingPlace(null);
    } catch (err) {
      showToast(
        err instanceof Error ? err.message : "Errore durante il salvataggio",
        "error"
      );
    }
  };

  const handleDelete = async (place: PlaceOut) => {
    try {
      await deletePlace.mutateAsync(place.id);
      if (editingPlace?.id === place.id) {
        setFormOpen(false);
        setEditingPlace(null);
      }
      showToast(`Luogo "${place.name}" eliminato`, "info");
    } catch (err) {
      showToast(
        err instanceof Error ? err.message : "Errore durante l'eliminazione",
        "error"
      );
    }
  };

  return (
    <div
      className="fixed inset-0 z-[60] flex justify-end bg-black/30 backdrop-blur-[1px]"
      onClick={onClose}
    >
      <aside
        role="dialog"
        aria-label="Libreria Luoghi"
        onClick={(e) => e.stopPropagation()}
        className="flex h-full w-full max-w-lg flex-col border-l border-zinc-200 bg-white shadow-2xl"
      >
        <div className="flex items-center justify-between border-b border-zinc-100 px-5 py-4">
          <div className="flex items-center gap-2">
            <MapPin className="h-4 w-4 text-fuchsia-600" />
            <h2 className="text-sm font-semibold text-zinc-900">
              Libreria Luoghi
            </h2>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={openCreateForm}
              className="inline-flex items-center gap-1 rounded-lg bg-zinc-900 px-2.5 py-1.5 text-xs font-medium text-white hover:bg-zinc-800"
            >
              <Plus className="h-3.5 w-3.5" />
              Nuovo luogo
            </button>
            <button
              type="button"
              onClick={onClose}
              aria-label="Chiudi libreria luoghi"
              className="rounded-lg p-1.5 text-zinc-400 hover:bg-zinc-100 hover:text-zinc-700"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>

        <div className="flex-1 space-y-4 overflow-y-auto p-5">
          {formOpen && (
            <form
              onSubmit={handleSubmit}
              className="space-y-3 rounded-xl border border-zinc-200 bg-zinc-50/70 p-4"
            >
              <div className="flex items-center justify-between">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-zinc-700">
                  {editingPlace ? `Modifica ${editingPlace.name}` : "Nuovo luogo"}
                </h3>
                <button
                  type="button"
                  onClick={() => setFormOpen(false)}
                  className="text-xs text-zinc-500 hover:text-zinc-800"
                >
                  Chiudi
                </button>
              </div>

              {/* Geocoding Quick Fill */}
              <div className="flex gap-1.5">
                <input
                  type="text"
                  value={geoQuery}
                  onChange={(e) => setGeoQuery(e.target.value)}
                  placeholder="Cerca indirizzo per autocompilare..."
                  aria-label="Cerca indirizzo per autocompilare"
                  className="w-full rounded-lg border border-zinc-200 bg-white px-2.5 py-1.5 text-xs text-zinc-900 focus:border-zinc-400 focus:outline-none"
                />
                <button
                  type="button"
                  onClick={handleGeoSearch}
                  disabled={geoLoading}
                  className="inline-flex shrink-0 items-center gap-1 rounded-lg border border-zinc-200 bg-white px-2.5 py-1.5 text-xs font-medium text-zinc-700 hover:bg-zinc-100"
                >
                  <Search className="h-3 w-3" />
                  {geoLoading ? "..." : "Cerca"}
                </button>
              </div>

              {geoResults.length > 0 && (
                <ul className="max-h-32 space-y-1 overflow-y-auto rounded-lg border border-zinc-200 bg-white p-1.5">
                  {geoResults.map((res, idx) => (
                    <li key={idx}>
                      <button
                        type="button"
                        onClick={() => applyGeoResult(res)}
                        className="w-full rounded-md px-2 py-1 text-left text-xs hover:bg-zinc-100"
                      >
                        <span className="font-medium text-zinc-900">
                          {res.name}
                        </span>
                        {res.address && (
                          <span className="block truncate text-[11px] text-zinc-500">
                            {res.address}
                          </span>
                        )}
                      </button>
                    </li>
                  ))}
                </ul>
              )}

              <div className="grid grid-cols-2 gap-2.5">
                <div>
                  <label
                    htmlFor="place-name"
                    className="mb-1 block text-[11px] font-medium text-zinc-600"
                  >
                    Nome luogo
                  </label>
                  <input
                    id="place-name"
                    type="text"
                    required
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    placeholder="Es. Comune di Torrenova"
                    className="w-full rounded-lg border border-zinc-200 bg-white px-2.5 py-1.5 text-xs text-zinc-900 focus:border-zinc-400 focus:outline-none"
                  />
                </div>
                <div>
                  <label
                    htmlFor="place-slug"
                    className="mb-1 block text-[11px] font-medium text-zinc-600"
                  >
                    Slug (@quick-add)
                  </label>
                  <input
                    id="place-slug"
                    type="text"
                    value={slug}
                    onChange={(e) => setSlug(e.target.value)}
                    placeholder="auto se vuoto"
                    className="w-full rounded-lg border border-zinc-200 bg-white px-2.5 py-1.5 text-xs text-zinc-900 focus:border-zinc-400 focus:outline-none"
                  />
                </div>
              </div>

              <div>
                <label
                  htmlFor="place-address"
                  className="mb-1 block text-[11px] font-medium text-zinc-600"
                >
                  Indirizzo
                </label>
                <input
                  id="place-address"
                  type="text"
                  value={address}
                  onChange={(e) => setAddress(e.target.value)}
                  placeholder="Via, Piazza, Città..."
                  className="w-full rounded-lg border border-zinc-200 bg-white px-2.5 py-1.5 text-xs text-zinc-900 focus:border-zinc-400 focus:outline-none"
                />
              </div>

              <div className="grid grid-cols-2 gap-2.5">
                <div>
                  <label
                    htmlFor="place-lat"
                    className="mb-1 block text-[11px] font-medium text-zinc-600"
                  >
                    Latitudine
                  </label>
                  <input
                    id="place-lat"
                    type="number"
                    step="any"
                    min={-90}
                    max={90}
                    required
                    value={latitude}
                    onChange={(e) => setLatitude(e.target.value)}
                    className="w-full rounded-lg border border-zinc-200 bg-white px-2.5 py-1.5 text-xs text-zinc-900 focus:border-zinc-400 focus:outline-none"
                  />
                </div>
                <div>
                  <label
                    htmlFor="place-lng"
                    className="mb-1 block text-[11px] font-medium text-zinc-600"
                  >
                    Longitudine
                  </label>
                  <input
                    id="place-lng"
                    type="number"
                    step="any"
                    min={-180}
                    max={180}
                    required
                    value={longitude}
                    onChange={(e) => setLongitude(e.target.value)}
                    className="w-full rounded-lg border border-zinc-200 bg-white px-2.5 py-1.5 text-xs text-zinc-900 focus:border-zinc-400 focus:outline-none"
                  />
                </div>
              </div>

              <div className="grid grid-cols-3 gap-2.5">
                <div>
                  <label
                    htmlFor="place-monogram"
                    className="mb-1 block text-[11px] font-medium text-zinc-600"
                  >
                    Sigla GTA
                  </label>
                  <input
                    id="place-monogram"
                    type="text"
                    maxLength={2}
                    value={monogram}
                    onChange={(e) => setMonogram(e.target.value)}
                    placeholder="Auto"
                    className="w-full rounded-lg border border-zinc-200 bg-white px-2.5 py-1.5 text-xs font-bold text-zinc-900 focus:border-zinc-400 focus:outline-none"
                  />
                </div>
                <div>
                  <label
                    htmlFor="place-radius"
                    className="mb-1 block text-[11px] font-medium text-zinc-600"
                  >
                    Raggio (m)
                  </label>
                  <input
                    id="place-radius"
                    type="number"
                    min={30}
                    max={2000}
                    value={radiusMeters}
                    onChange={(e) => setRadiusMeters(e.target.value)}
                    className="w-full rounded-lg border border-zinc-200 bg-white px-2.5 py-1.5 text-xs text-zinc-900 focus:border-zinc-400 focus:outline-none"
                  />
                </div>
                <div>
                  <label
                    htmlFor="place-area"
                    className="mb-1 block text-[11px] font-medium text-zinc-600"
                  >
                    Area
                  </label>
                  <select
                    id="place-area"
                    value={areaId}
                    onChange={(e) => setAreaId(e.target.value)}
                    className="w-full rounded-lg border border-zinc-200 bg-white px-2 py-1.5 text-xs text-zinc-900 focus:border-zinc-400 focus:outline-none"
                  >
                    <option value="">Nessuna</option>
                    {areas.map((a) => (
                      <option key={a.id} value={a.id}>
                        {a.name}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-1.5">
                  <span className="text-[11px] font-medium text-zinc-600">
                    Colore:
                  </span>
                  {COLOR_PRESETS.map((preset) => (
                    <button
                      key={preset}
                      type="button"
                      onClick={() => setColor(preset)}
                      aria-label={`Colore ${preset}`}
                      className={`h-5 w-5 rounded-full border-2 ${
                        color === preset ? "border-zinc-900" : "border-white"
                      }`}
                      style={{ backgroundColor: preset }}
                    />
                  ))}
                </div>

                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => setFormOpen(false)}
                    className="rounded-lg px-3 py-1.5 text-xs font-medium text-zinc-600 hover:bg-zinc-200/70"
                  >
                    Annulla
                  </button>
                  <button
                    type="submit"
                    disabled={createPlace.isPending || updatePlace.isPending}
                    className="rounded-lg bg-zinc-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-zinc-800 disabled:opacity-50"
                  >
                    Salva luogo
                  </button>
                </div>
              </div>
            </form>
          )}

          {/* Filter & Archived Toggle */}
          <div className="flex items-center gap-2">
            <div className="relative flex-1">
              <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-zinc-400" />
              <input
                type="text"
                value={filterText}
                onChange={(e) => setFilterText(e.target.value)}
                placeholder="Filtra luoghi..."
                aria-label="Filtra luoghi"
                className="w-full rounded-lg border border-zinc-200 py-1.5 pl-8 pr-3 text-xs text-zinc-900 placeholder:text-zinc-400 focus:border-zinc-400 focus:outline-none"
              />
            </div>
            <label className="inline-flex cursor-pointer items-center gap-1.5 text-xs text-zinc-600">
              <input
                type="checkbox"
                checked={includeArchived}
                onChange={(e) => setIncludeArchived(e.target.checked)}
                className="h-3.5 w-3.5 rounded border-zinc-300"
              />
              Archiviati
            </label>
          </div>

          {/* Places List */}
          {isLoading ? (
            <div className="space-y-2">
              <div className="h-16 animate-pulse rounded-xl bg-zinc-100" />
              <div className="h-16 animate-pulse rounded-xl bg-zinc-100" />
            </div>
          ) : filteredPlaces.length === 0 ? (
            <div className="rounded-xl border border-dashed border-zinc-200 px-4 py-8 text-center text-xs text-zinc-500">
              Nessun luogo salvato trovato.
            </div>
          ) : (
            <ul className="space-y-2">
              {filteredPlaces.map((place) => (
                <li
                  key={place.id}
                  className="flex items-start justify-between gap-3 rounded-xl border border-zinc-200 bg-white p-3"
                >
                  <div className="flex min-w-0 items-start gap-2.5">
                    <span
                      className="mt-0.5 inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-full text-xs font-bold text-white"
                      style={{ backgroundColor: place.color || "#18181b" }}
                    >
                      {place.monogram}
                    </span>
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="truncate text-sm font-semibold text-zinc-900">
                          {place.name}
                        </span>
                        <code className="rounded bg-zinc-100 px-1.5 py-0.5 text-[10px] text-zinc-600">
                          @{place.slug}
                        </code>
                      </div>
                      {place.address && (
                        <p className="mt-0.5 truncate text-xs text-zinc-500">
                          {place.address}
                        </p>
                      )}
                      <div className="mt-1 flex flex-wrap items-center gap-2 text-[11px] text-zinc-500">
                        <span>Raggio: {place.radius_meters}m</span>
                        {place.area_name && (
                          <span className="rounded bg-zinc-100 px-1.5 py-0.5 text-zinc-700">
                            {place.area_name}
                          </span>
                        )}
                        <span className="rounded bg-fuchsia-50 px-1.5 py-0.5 font-medium text-fuchsia-700">
                          {place.open_task_count} task aperti
                        </span>
                      </div>
                    </div>
                  </div>

                  <div className="flex shrink-0 items-center gap-1">
                    <button
                      type="button"
                      onClick={() => openEditForm(place)}
                      aria-label={`Modifica ${place.name}`}
                      className="rounded-lg p-1.5 text-zinc-400 hover:bg-zinc-100 hover:text-zinc-700"
                    >
                      <Pencil className="h-3.5 w-3.5" />
                    </button>
                    <button
                      type="button"
                      onClick={() => handleDelete(place)}
                      disabled={deletePlace.isPending}
                      aria-label={`Elimina ${place.name}`}
                      className="rounded-lg p-1.5 text-zinc-400 hover:bg-red-50 hover:text-red-600"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </div>
      </aside>
    </div>
  );
}
