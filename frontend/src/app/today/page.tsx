import { Sun } from "lucide-react";
import { FocusAdvisorCard } from "@/components/FocusAdvisorCard";
import { TaskViewPage } from "@/components/TaskViewPage";
import { TodayHabitsWidget } from "@/components/TodayHabitsWidget";

export default function TodayPage() {
  return (
    <TaskViewPage
      title="Oggi"
      subtitle="Focus sulle attività in scadenza oggi e su quelle scadute."
      icon={<Sun className="h-6 w-6 text-emerald-600" />}
      queryParams={{ view: "today" }}
      mode="today"
      quickAddPlaceholder="Aggiungi attività per oggi... (es. Chiamare Marco oggi !!1 ~15m)"
      emptyMessage="Nessuna attività per oggi. Goditi la giornata o cattura qualcosa!"
      topSlot={
        <div className="space-y-3">
          <TodayHabitsWidget />
          <FocusAdvisorCard />
        </div>
      }
    />
  );
}
