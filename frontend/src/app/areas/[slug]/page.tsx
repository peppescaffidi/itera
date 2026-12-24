"use client";

import React from "react";
import { useParams } from "next/navigation";
import { Briefcase, Folder, GraduationCap, Home } from "lucide-react";
import { TaskViewPage } from "@/components/TaskViewPage";
import { useAreas } from "@/lib/hooks";

export default function AreaPage() {
  const params = useParams<{ slug: string }>();
  const slug = params?.slug ?? "";
  const { data: areas = [] } = useAreas();

  const area = areas.find((a) => a.slug === slug);

  const icon =
    slug === "home" ? (
      <Home className="h-6 w-6 text-emerald-600" />
    ) : slug === "lavoro" ? (
      <Briefcase className="h-6 w-6 text-blue-600" />
    ) : slug === "studio" ? (
      <GraduationCap className="h-6 w-6 text-purple-600" />
    ) : (
      <Folder className="h-6 w-6 text-zinc-600" />
    );

  return (
    <TaskViewPage
      title={area ? area.name : slug.charAt(0).toUpperCase() + slug.slice(1)}
      subtitle="Tutte le attività attive di questa area."
      icon={icon}
      queryParams={area ? { area_id: area.id } : {}}
      quickAddPlaceholder={`Aggiungi attività in #${area?.name ?? slug}...`}
      emptyMessage="Nessuna attività in questa area."
    />
  );
}
