import { CheckCircle2 } from "lucide-react";
import { TaskViewPage } from "@/components/TaskViewPage";

export default function CompletedPage() {
  return (
    <TaskViewPage
      title="Completate"
      subtitle="Storico delle attività portate a termine."
      icon={<CheckCircle2 className="h-6 w-6 text-zinc-500" />}
      queryParams={{ view: "completed" }}
      showQuickAdd={false}
      emptyMessage="Nessuna attività completata finora."
    />
  );
}
