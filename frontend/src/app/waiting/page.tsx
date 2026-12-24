import { Hourglass } from "lucide-react";
import { TaskViewPage } from "@/components/TaskViewPage";

export default function WaitingPage() {
  return (
    <TaskViewPage
      title="In attesa"
      subtitle="Attività delegate o bloccate in attesa di risposta."
      icon={<Hourglass className="h-6 w-6 text-amber-600" />}
      queryParams={{ view: "waiting_for" }}
      quickAddPlaceholder="Aggiungi in attesa... (es. Risposta commercialista @attesa #Lavoro)"
      emptyMessage="Nessuna attività in attesa."
    />
  );
}
