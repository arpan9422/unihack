import { Sparkles, Clock, AlertCircle, Zap } from "lucide-react";

export function MetricsCards() {
  const metrics = [
    { label: "Pending Enrichment", value: "142", icon: Clock, color: "text-blue-500", bg: "bg-blue-50" },
    { label: "In Progress", value: "28", icon: Sparkles, color: "text-purple-500", bg: "bg-purple-50" },
    { label: "Needs Review", value: "15", icon: AlertCircle, color: "text-yellow-500", bg: "bg-yellow-50" },
    { label: "Automation Rate", value: "94%", icon: Zap, color: "text-green-500", bg: "bg-green-50" }
  ];

  return (
    <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6">
      {metrics.map((metric, idx) => {
        const Icon = metric.icon;
        return (
          <div key={idx} className="bg-white rounded-xl shadow-sm border border-gray-200 p-6 flex items-center gap-4">
            <div className={`w-12 h-12 rounded-lg flex items-center justify-center ${metric.bg} ${metric.color}`}>
              <Icon size={24} />
            </div>
            <div>
              <div className="text-sm font-medium text-gray-500">{metric.label}</div>
              <div className="text-2xl font-bold text-gray-900 mt-1">{metric.value}</div>
            </div>
          </div>
        );
      })}
    </div>
  );
}
