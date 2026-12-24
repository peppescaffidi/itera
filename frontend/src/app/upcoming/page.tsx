import { CalendarDays } from "lucide-react";
import { TaskViewPage } from "@/components/TaskViewPage";

export default function UpcomingPage() {
  return (
    <TaskViewPage
      title="Prossimi 7 giorni"
      subtitle="Pianificazione settimanale raggruppata per giorno."
      icon={<CalendarDays className="h-6 w-6 text-indigo-600" />}
      queryParams={{ view: "upcoming" }}
      mode="upcoming"
      emptyMessage="Nessuna attività pianificata nei prossimi 7 giorni."
    />
  );
}
