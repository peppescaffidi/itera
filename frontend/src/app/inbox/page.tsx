import { Inbox } from "lucide-react";
import { TaskViewPage } from "@/components/TaskViewPage";

export default function InboxPage() {
  return (
    <TaskViewPage
      title="In arrivo"
      subtitle="Cattura tutto qui, poi organizza per area, progetto o data."
      icon={<Inbox className="h-6 w-6 text-blue-600" />}
      queryParams={{ view: "inbox" }}
      emptyMessage="Inbox vuota! Ottimo lavoro."
    />
  );
}
