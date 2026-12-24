"use client";

import React from "react";
import { useParams } from "next/navigation";
import { FolderKanban } from "lucide-react";
import { TaskViewPage } from "@/components/TaskViewPage";
import { LinkedWikiNotesSection } from "@/components/wiki/LinkedWikiNotesSection";
import { extensions } from "@/lib/extensions";
import { useAreas } from "@/lib/hooks";
import type { ProjectNode } from "@/lib/types";

function findProject(
  projects: ProjectNode[],
  id: string
): ProjectNode | undefined {
  for (const p of projects) {
    if (p.id === id) return p;
    if (p.subprojects?.length) {
      const found = findProject(p.subprojects, id);
      if (found) return found;
    }
  }
  return undefined;
}

export default function ProjectPage() {
  const params = useParams<{ id: string }>();
  const projectId = params?.id ?? "";
  const { data: areas = [] } = useAreas();
  const renderTaskExtra = extensions.useProjectTaskExtra(projectId);
  const ProjectHeaderExtra = extensions.ProjectHeaderExtra;

  let project: ProjectNode | undefined;
  let areaName = "";
  for (const area of areas) {
    const found = findProject(area.projects, projectId);
    if (found) {
      project = found;
      areaName = area.name;
      break;
    }
  }

  return (
    <div className="space-y-4">
      {ProjectHeaderExtra && projectId && (
        <ProjectHeaderExtra projectId={projectId} />
      )}

      {projectId && (
        <LinkedWikiNotesSection
          entityType="project"
          entityId={projectId}
          defaultNoteTitle={project ? project.name : "Progetto"}
        />
      )}

      <TaskViewPage
        title={project ? project.name : "Progetto"}
        subtitle={areaName ? `Area: ${areaName}` : "Attività del progetto"}
        icon={<FolderKanban className="h-6 w-6 text-indigo-600" />}
        queryParams={{ project_id: projectId }}
        quickAddPlaceholder={
          project
            ? `Aggiungi attività in #${areaName}/${project.name}...`
            : "Aggiungi attività al progetto..."
        }
        emptyMessage="Nessuna attività in questo progetto."
        renderTaskExtra={renderTaskExtra}
      />
    </div>
  );
}
