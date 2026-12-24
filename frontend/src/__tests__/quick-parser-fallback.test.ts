import { describe, it, expect } from "vitest";
import { fallbackParsePreview } from "@/lib/quick-parser-fallback";
import type { AreaWithProjects, PlaceOut } from "@/lib/types";

describe("fallbackParsePreview recurrence", () => {
  it("parses 'ogni giorno' and 'tutti i giorni'", () => {
    const r1 = fallbackParsePreview("Prendere vitamine ogni giorno", []);
    expect(r1.title).toBe("Prendere vitamine");
    expect(r1.recurrence_rule).toEqual({
      frequency: "daily",
      interval: 1,
      label: "Ogni giorno",
    });

    const r2 = fallbackParsePreview("Leggere 20 minuti tutti i giorni", []);
    expect(r2.title).toBe("Leggere 20 minuti");
    expect(r2.recurrence_rule).toEqual({
      frequency: "daily",
      interval: 1,
      label: "Ogni giorno",
    });
  });

  it("parses 'ogni giorno feriale' and 'ogni weekend'", () => {
    const r1 = fallbackParsePreview("Standup ogni giorno feriale", []);
    expect(r1.title).toBe("Standup");
    expect(r1.recurrence_rule).toEqual({
      frequency: "weekdays",
      interval: 1,
      label: "Giorni feriali (lun-ven)",
    });

    const r2 = fallbackParsePreview("Pulizie ogni weekend", []);
    expect(r2.title).toBe("Pulizie");
    expect(r2.recurrence_rule).toEqual({
      frequency: "weekends",
      interval: 1,
      label: "Ogni weekend",
    });
  });

  it("parses 'ogni settimana', 'ogni mese', 'ogni anno'", () => {
    const w = fallbackParsePreview("Spesa ogni settimana", []);
    expect(w.title).toBe("Spesa");
    expect(w.recurrence_rule).toEqual({
      frequency: "weekly",
      interval: 1,
      label: "Ogni settimana",
    });

    const m = fallbackParsePreview("Pagare affitto ogni mese", []);
    expect(m.title).toBe("Pagare affitto");
    expect(m.recurrence_rule).toEqual({
      frequency: "monthly",
      interval: 1,
      label: "Ogni mese",
    });

    const y = fallbackParsePreview("Revisione auto ogni anno", []);
    expect(y.title).toBe("Revisione auto");
    expect(y.recurrence_rule).toEqual({
      frequency: "yearly",
      interval: 1,
      label: "Ogni anno",
    });
  });

  it("parses specific weekdays like 'ogni lunedì' and 'ogni domenica'", () => {
    const mon = fallbackParsePreview("Report settimanale ogni lunedì", []);
    expect(mon.title).toBe("Report settimanale");
    expect(mon.recurrence_rule).toEqual({
      frequency: "weekly",
      interval: 1,
      weekdays: [0],
      label: "Ogni lunedì",
    });

    const sun = fallbackParsePreview("Pianificazione ogni domenica", []);
    expect(sun.title).toBe("Pianificazione");
    expect(sun.recurrence_rule).toEqual({
      frequency: "weekly",
      interval: 1,
      weekdays: [6],
      label: "Ogni domenica",
    });
  });

  it("parses 'ogni N giorni/settimane/mesi'", () => {
    const d = fallbackParsePreview("Annaffiare piante ogni 3 giorni", []);
    expect(d.title).toBe("Annaffiare piante");
    expect(d.recurrence_rule).toEqual({
      frequency: "daily",
      interval: 3,
      label: "Ogni 3 giorni",
    });

    const w = fallbackParsePreview("Tagliare erba ogni 2 settimane", []);
    expect(w.title).toBe("Tagliare erba");
    expect(w.recurrence_rule).toEqual({
      frequency: "weekly",
      interval: 2,
      label: "Ogni 2 settimane",
    });

    const m = fallbackParsePreview("Dentista ogni 6 mesi", []);
    expect(m.title).toBe("Dentista");
    expect(m.recurrence_rule).toEqual({
      frequency: "monthly",
      interval: 6,
      label: "Ogni 6 mesi",
    });
  });

  it("returns null recurrence_rule when no recurrence is present", () => {
    const res = fallbackParsePreview("Comprare latte domani", []);
    expect(res.recurrence_rule).toBeNull();
  });
});

describe("fallbackParsePreview @luogo", () => {
  const areas: AreaWithProjects[] = [
    {
      id: "a-lavoro",
      name: "Lavoro",
      slug: "lavoro",
      icon: "briefcase",
      color: "#3b82f6",
      sort_order: 1,
      task_count: 0,
      projects: [],
    },
    {
      id: "a-home",
      name: "Home",
      slug: "home",
      icon: "home",
      color: "#10b981",
      sort_order: 2,
      task_count: 0,
      projects: [],
    },
  ];

  const places: PlaceOut[] = [
    {
      id: "pl-comune",
      name: "Comune di Torrenova",
      slug: "comune",
      address: "Piazza Autonomia, Torrenova",
      latitude: 38.09,
      longitude: 14.68,
      radius_meters: 150,
      monogram: "C",
      color: "#ec4899",
      area_id: "a-lavoro",
      area_name: "Lavoro",
      external_place_id: null,
      is_archived: false,
      open_task_count: 2,
      created_at: "2026-12-01T00:00:00Z",
      updated_at: "2026-12-01T00:00:00Z",
    },
  ];

  it("resolves @slug to place, inherits area when unspecified, and activates task", () => {
    const res = fallbackParsePreview("Protocollo pratica @comune", areas, places);
    expect(res.title).toBe("Protocollo pratica");
    expect(res.place_id).toBe("pl-comune");
    expect(res.place_name).toBe("Comune di Torrenova");
    expect(res.place_monogram).toBe("C");
    expect(res.area_id).toBe("a-lavoro");
    expect(res.area_name).toBe("Lavoro");
    expect(res.status).toBe("active");
    expect(res.warnings).toEqual([]);
  });

  it("resolves quoted @\"Place Name\" and keeps explicit #Area over place area", () => {
    const res = fallbackParsePreview(
      'Ritirare certificato @"Comune di Torrenova" #Home',
      areas,
      places
    );
    expect(res.title).toBe("Ritirare certificato");
    expect(res.place_id).toBe("pl-comune");
    expect(res.area_id).toBe("a-home");
    expect(res.area_name).toBe("Home");
  });

  it("preserves reserved status tokens @attesa and @someday alongside @luogo", () => {
    const r1 = fallbackParsePreview("Aspettare firma @attesa @comune", areas, places);
    expect(r1.status).toBe("waiting_for");
    expect(r1.place_id).toBe("pl-comune");
    expect(r1.title).toBe("Aspettare firma");

    const r2 = fallbackParsePreview("Valutare bando @someday", areas, places);
    expect(r2.status).toBe("someday_maybe");
    expect(r2.place_id).toBeNull();
  });

  it("emits warning when @place token is unknown", () => {
    const res = fallbackParsePreview("Passare in banca @banca", areas, places);
    expect(res.place_id).toBeNull();
    expect(res.warnings).toContain("Luogo '@banca' non trovato");
  });

  it("resolves unquoted multi-word project #AI Governance and applies defaultContext", () => {
    const extendedAreas = [
      ...areas,
      {
        id: "a-lavoro",
        name: "Lavoro",
        slug: "lavoro",
        color: "#6366f1",
        sort_order: 2,
        projects: [
          {
            id: "p-ai-gov",
            name: "AI Governance",
            area_id: "a-lavoro",
            parent_id: null,
            color: null,
            is_archived: false,
            subprojects: [],
          },
        ],
      },
    ];

    const r1 = fallbackParsePreview(
      "Implementare la funzionalità X #AI Governance",
      extendedAreas,
      places
    );
    expect(r1.title).toBe("Implementare la funzionalità X");
    expect(r1.project_id).toBe("p-ai-gov");
    expect(r1.area_id).toBe("a-lavoro");
    expect(r1.status).toBe("active");

    const r2 = fallbackParsePreview("Nuovo task", extendedAreas, places, {
      default_project_id: "p-ai-gov",
    });
    expect(r2.project_id).toBe("p-ai-gov");
    expect(r2.area_id).toBe("a-lavoro");
    expect(r2.status).toBe("active");

    const r3 = fallbackParsePreview("In attesa risposta", extendedAreas, places, {
      default_status: "waiting_for",
    });
    expect(r3.status).toBe("waiting_for");
  });
});
