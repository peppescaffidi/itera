import { Sparkles } from "lucide-react";
import { TaskViewPage } from "@/components/TaskViewPage";

export default function SomedayPage() {
  return (
    <TaskViewPage
      title="Someday Maybe"
      subtitle="Idee, progetti futuri e cose da valutare senza urgenza."
      icon={<Sparkles className="h-6 w-6 text-purple-600" />}
      queryParams={{ view: "someday_maybe" }}
      quickAddPlaceholder="Aggiungi idea... (es. Corso fotografia @someday #Studio)"
      emptyMessage="Nessuna attività in Someday Maybe."
    />
  );
}
