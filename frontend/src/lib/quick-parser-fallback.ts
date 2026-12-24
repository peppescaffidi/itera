import type {
  AreaWithProjects,
  ParsePreviewOut,
  PlaceOut,
  Priority,
  ProjectNode,
  RecurrenceFrequency,
  RecurrenceRule,
  TaskStatus,
} from "./types";
import { addDaysISO, getTodayISO, getTomorrowISO } from "./date";

export interface AutocompleteOption {
  label: string;
  insertText: string;
  areaId: string;
  areaName: string;
  projectId: string | null;
  projectName: string | null;
  color: string | null;
}

export function flattenAreaProjectOptions(
  areas: AreaWithProjects[]
): AutocompleteOption[] {
  const options: AutocompleteOption[] = [];

  const walkProject = (
    project: ProjectNode,
    area: AreaWithProjects,
    prefix: string
  ) => {
    const path = `${prefix}/${project.name}`;
    options.push({
      label: `#${path}`,
      insertText: `#${path}`,
      areaId: area.id,
      areaName: area.name,
      projectId: project.id,
      projectName: project.name,
      color: project.color || area.color,
    });
    for (const sub of project.subprojects || []) {
      if (!sub.is_archived) {
        walkProject(sub, area, path);
      }
    }
  };

  for (const area of areas) {
    options.push({
      label: `#${area.name}`,
      insertText: `#${area.name}`,
      areaId: area.id,
      areaName: area.name,
      projectId: null,
      projectName: null,
      color: area.color,
    });
    for (const proj of area.projects || []) {
      if (!proj.is_archived) {
        walkProject(proj, area, area.name);
      }
    }
  }
  return options;
}

const ITALIAN_WEEKDAYS: Array<{
  pattern: string;
  index: number;
  label: string;
}> = [
  { pattern: "luned[iì]", index: 0, label: "lunedì" },
  { pattern: "marted[iì]", index: 1, label: "martedì" },
  { pattern: "mercoled[iì]", index: 2, label: "mercoledì" },
  { pattern: "gioved[iì]", index: 3, label: "giovedì" },
  { pattern: "venerd[iì]", index: 4, label: "venerdì" },
  { pattern: "sabato", index: 5, label: "sabato" },
  { pattern: "domenica", index: 6, label: "domenica" },
];

function extractRecurrenceFallback(input: string): {
  text: string;
  recurrence_rule: RecurrenceRule | null;
} {
  let text = input;
  let recurrence_rule: RecurrenceRule | null = null;

  // 1. "ogni N giorni/settimane/mesi/anni"
  const intervalMatch = text.match(
    /(?:^|\s)ogni\s+(\d+)\s+(giorn[oi]|settiman[ae]|mes[ei]|ann[oi])(?=\s|$)/i
  );
  if (intervalMatch) {
    const interval = Math.max(1, parseInt(intervalMatch[1], 10));
    const unitRaw = intervalMatch[2].toLowerCase();
    let frequency: RecurrenceFrequency = "daily";
    let unitLabel = interval === 1 ? "giorno" : "giorni";
    if (unitRaw.startsWith("settiman")) {
      frequency = "weekly";
      unitLabel = interval === 1 ? "settimana" : "settimane";
    } else if (unitRaw.startsWith("mes")) {
      frequency = "monthly";
      unitLabel = interval === 1 ? "mese" : "mesi";
    } else if (unitRaw.startsWith("ann")) {
      frequency = "yearly";
      unitLabel = interval === 1 ? "anno" : "anni";
    }
    recurrence_rule = {
      frequency,
      interval,
      label: interval === 1 ? `Ogni ${unitLabel}` : `Ogni ${interval} ${unitLabel}`,
    };
    text = text.replace(intervalMatch[0], " ");
    return { text, recurrence_rule };
  }

  // 2. "ogni giorno feriale" / "giorni feriali"
  const weekdaysMatch = text.match(
    /(?:^|\s)(?:ogni\s+giorno\s+feriale|tutti\s+i\s+giorni\s+feriali)(?=\s|$)/i
  );
  if (weekdaysMatch) {
    recurrence_rule = {
      frequency: "weekdays",
      interval: 1,
      label: "Giorni feriali (lun-ven)",
    };
    text = text.replace(weekdaysMatch[0], " ");
    return { text, recurrence_rule };
  }

  // 3. "ogni <weekday>"
  for (const wd of ITALIAN_WEEKDAYS) {
    const re = new RegExp(`(?:^|\\s)ogni\\s+${wd.pattern}(?=\\s|$)`, "i");
    const m = text.match(re);
    if (m) {
      recurrence_rule = {
        frequency: "weekly",
        interval: 1,
        weekdays: [wd.index],
        label: `Ogni ${wd.label}`,
      };
      text = text.replace(m[0], " ");
      return { text, recurrence_rule };
    }
  }

  // 4. Simple presets: ogni giorno / tutti i giorni / ogni weekend / ogni settimana / ogni mese / ogni anno
  const simplePatterns: Array<{
    regex: RegExp;
    rule: RecurrenceRule;
  }> = [
    {
      regex: /(?:^|\s)(?:ogni\s+giorno|tutti\s+i\s+giorni)(?=\s|$)/i,
      rule: { frequency: "daily", interval: 1, label: "Ogni giorno" },
    },
    {
      regex: /(?:^|\s)(?:ogni\s+weekend|tutti\s+i\s+weekend)(?=\s|$)/i,
      rule: { frequency: "weekends", interval: 1, label: "Ogni weekend" },
    },
    {
      regex: /(?:^|\s)(?:ogni\s+settimana|tutte\s+le\s+settimane)(?=\s|$)/i,
      rule: { frequency: "weekly", interval: 1, label: "Ogni settimana" },
    },
    {
      regex: /(?:^|\s)(?:ogni\s+mese|tutti\s+i\s+mesi)(?=\s|$)/i,
      rule: { frequency: "monthly", interval: 1, label: "Ogni mese" },
    },
    {
      regex: /(?:^|\s)(?:ogni\s+anno|tutti\s+gli\s+anni)(?=\s|$)/i,
      rule: { frequency: "yearly", interval: 1, label: "Ogni anno" },
    },
  ];

  for (const { regex, rule } of simplePatterns) {
    const m = text.match(regex);
    if (m) {
      recurrence_rule = rule;
      text = text.replace(m[0], " ");
      return { text, recurrence_rule };
    }
  }

  return { text, recurrence_rule: null };
}

export interface PlaceAutocompleteOption {
  kind: "place" | "status";
  id: string;
  label: string;
  sublabel: string;
  insertText: string;
  monogram: string | null;
  color: string | null;
  slug?: string;
}

const RESERVED_STATUS_SHORTCUTS: PlaceAutocompleteOption[] = [
  {
    kind: "status",
    id: "status-attesa",
    label: "@attesa",
    sublabel: "Stato: In attesa",
    insertText: "@attesa",
    monogram: null,
    color: null,
  },
  {
    kind: "status",
    id: "status-someday",
    label: "@someday",
    sublabel: "Stato: Someday Maybe",
    insertText: "@someday",
    monogram: null,
    color: null,
  },
];

export function buildAtAutocompleteOptions(
  places: PlaceOut[]
): PlaceAutocompleteOption[] {
  const placeOpts: PlaceAutocompleteOption[] = places
    .filter((p) => !p.is_archived)
    .map((p) => ({
      kind: "place",
      id: p.id,
      label: p.name,
      sublabel: p.address ? `${p.address} · @${p.slug}` : `@${p.slug}`,
      insertText: `@${p.slug}`,
      monogram: p.monogram,
      color: p.color,
      slug: p.slug,
    }));

  return [...placeOpts, ...RESERVED_STATUS_SHORTCUTS];
}

const RESERVED_STATUS_TOKENS = new Set(["attesa", "waiting", "someday", "forse"]);

function normalizePlaceToken(value: string): string {
  return value
    .trim()
    .replace(/^["']|["']$/g, "")
    .toLowerCase()
    .replace(/[-_]+/g, " ");
}

function findMatchingPlace(token: string, places: PlaceOut[]): PlaceOut | null {
  const activePlaces = places.filter((p) => !p.is_archived);
  const tokenLower = token.toLowerCase();
  const tokenNorm = normalizePlaceToken(token);

  for (const place of activePlaces) {
    if (place.slug.toLowerCase() === tokenLower) return place;
  }
  for (const place of activePlaces) {
    if (
      place.name.trim().toLowerCase() === tokenLower ||
      normalizePlaceToken(place.name) === tokenNorm
    ) {
      return place;
    }
  }
  for (const place of activePlaces) {
    if (
      place.slug.toLowerCase().startsWith(tokenLower) ||
      place.name.trim().toLowerCase().startsWith(tokenLower) ||
      normalizePlaceToken(place.name).startsWith(tokenNorm)
    ) {
      return place;
    }
  }
  return null;
}

export function fallbackParsePreview(
  rawText: string,
  areas: AreaWithProjects[],
  places: PlaceOut[] = []
): ParsePreviewOut {
  let text = rawText.trim();
  let priority: Priority = 4;
  let due_date: string | null = null;
  let due_time: string | null = null;
  let estimated_minutes: number | null = null;
  let status: TaskStatus = "inbox";
  let area_id: string | null = null;
  let area_name: string | null = null;
  let project_id: string | null = null;
  let project_name: string | null = null;
  let place_id: string | null = null;
  let place_name: string | null = null;
  let place_monogram: string | null = null;
  const warnings: string[] = [];

  const rec = extractRecurrenceFallback(text);
  text = rec.text;
  const recurrence_rule = rec.recurrence_rule;

  // Priority: !!1..!!4, p1..p4, !!
  text = text.replace(/(?:^|\s)(?:!!([1-4])|p([1-4])|!!)(?=\s|$)/gi, (_, a, b) => {
    const num = Number(a || b || 1);
    priority = (num >= 1 && num <= 4 ? num : 4) as Priority;
    return " ";
  });

  // Status: @attesa, @waiting, @someday, @forse
  text = text.replace(/(?:^|\s)@(attesa|waiting|someday|forse)(?=\s|$)/gi, (_, tag) => {
    const lower = tag.toLowerCase();
    status = lower === "attesa" || lower === "waiting" ? "waiting_for" : "someday_maybe";
    return " ";
  });

  // Duration: ~30m, ~1h, ~1.5h
  text = text.replace(/(?:^|\s)~(\d+(?:\.\d+)?)(m|h)(?=\s|$)/gi, (_, val, unit) => {
    const num = parseFloat(val);
    estimated_minutes = unit.toLowerCase() === "h" ? Math.round(num * 60) : Math.round(num);
    return " ";
  });

  // Simple Italian dates
  text = text.replace(/(?:^|\s)(oggi|domani|dopodomani)(?=\s|$)/gi, (_, word) => {
    const w = word.toLowerCase();
    if (w === "oggi") due_date = getTodayISO();
    else if (w === "domani") due_date = getTomorrowISO();
    else if (w === "dopodomani") due_date = addDaysISO(2);
    return " ";
  });

  // Time: alle 18, 18:30
  text = text.replace(/(?:^|\s)(?:alle\s+)?(\d{1,2}):(\d{2})(?=\s|$)/gi, (_, h, m) => {
    due_time = `${h.padStart(2, "0")}:${m}`;
    return " ";
  });

  // Hashtag #Area or #Area/Project
  const options = flattenAreaProjectOptions(areas);
  text = text.replace(/(?:^|\s)#([^\s]+)/g, (_, tag) => {
    const lower = tag.toLowerCase();
    const match = options.find(
      (opt) =>
        opt.insertText.slice(1).toLowerCase() === lower ||
        (opt.projectName && opt.projectName.toLowerCase() === lower)
    );
    if (match) {
      area_id = match.areaId;
      area_name = match.areaName;
      project_id = match.projectId;
      project_name = match.projectName;
      if (status === "inbox") status = "active";
    } else if (options.length > 0) {
      warnings.push(`Progetto o area "#${tag}" non trovato`);
    }
    return " ";
  });

  // Place @slug or @"Place Name" (preserving reserved status tokens)
  let placeResolved = false;
  text = text.replace(/(?:^|\s)@("[^"]+"|\S+)/g, (full, rawToken) => {
    const cleaned = rawToken.trim().replace(/^["']|["']$/g, "").trim();
    if (!cleaned || RESERVED_STATUS_TOKENS.has(cleaned.toLowerCase()) || placeResolved) {
      return full;
    }
    placeResolved = true;
    const matched = findMatchingPlace(cleaned, places);
    if (matched) {
      place_id = matched.id;
      place_name = matched.name;
      place_monogram = matched.monogram;
      if (!area_id && !project_id && matched.area_id) {
        area_id = matched.area_id;
        area_name = areas.find((a) => a.id === matched.area_id)?.name ?? matched.area_name ?? null;
      }
      if (status === "inbox") status = "active";
    } else {
      warnings.push(`Luogo '@${cleaned}' non trovato`);
    }
    return " ";
  });

  if (due_date && status === "inbox") {
    status = "active";
  }

  return {
    title: text.replace(/\s+/g, " ").trim() || rawText.trim(),
    priority,
    due_date,
    due_time,
    estimated_minutes,
    status,
    area_id,
    area_name,
    project_id,
    project_name,
    place_id,
    place_name,
    place_monogram,
    recurrence_rule,
    warnings,
  };
}
