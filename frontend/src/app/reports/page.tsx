import { AlertCircle } from "lucide-react";

export default function ReportsPage() {
  return (
    <div className="flex flex-col items-center justify-center h-[60vh] space-y-4">
      <AlertCircle size={48} className="text-yellow-500" />
      <h1 className="text-2xl font-bold text-gray-900">Reports Coming soon</h1>
      <p className="text-gray-500">This feature is currently under development.</p>
    </div>
  );
}
