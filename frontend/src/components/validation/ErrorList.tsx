import { ValidationError } from "@/types";
import { AlertCircle, Clock, ChevronRight } from "lucide-react";

export function ErrorList({ errors }: { errors: ValidationError[] }) {
  const getSeverityColor = (severity: string) => {
    switch (severity) {
      case "High": return "bg-red-100 text-red-700 border-red-200";
      case "Medium": return "bg-orange-100 text-orange-700 border-orange-200";
      case "Low": return "bg-yellow-100 text-yellow-700 border-yellow-200";
      default: return "bg-gray-100 text-gray-700 border-gray-200";
    }
  };

  return (
    <div className="bg-white rounded-xl shadow-sm border border-gray-200 overflow-hidden">
      <div className="p-6 border-b border-gray-200 flex justify-between items-center">
        <div>
          <h3 className="text-lg font-bold text-gray-900">Recent Validation Errors</h3>
          <p className="text-sm text-gray-500 mt-1">Issues requiring manual intervention</p>
        </div>
        <button className="text-sm font-medium text-blue-600 hover:text-blue-700 transition-colors">
          View All Errors
        </button>
      </div>

      <div className="divide-y divide-gray-100">
        {errors.map((error) => (
          <div key={error.id} className="p-6 hover:bg-gray-50 transition-colors group cursor-pointer flex gap-4 items-start">
            <div className="mt-1">
              <AlertCircle size={20} className={error.severity === "High" ? "text-red-500" : error.severity === "Medium" ? "text-orange-500" : "text-yellow-500"} />
            </div>
            
            <div className="flex-1">
              <div className="flex items-center gap-3 mb-2">
                <span className={`text-xs font-medium px-2 py-0.5 rounded-full border ${getSeverityColor(error.severity)}`}>
                  {error.severity} Severity
                </span>
                <span className="text-sm font-medium text-gray-900">{error.productTitle}</span>
                <span className="text-xs text-gray-400">({error.productId})</span>
              </div>
              <p className="text-sm text-gray-600 leading-relaxed mb-3">
                {error.issue}
              </p>
              <div className="flex items-center gap-2 text-xs text-gray-400">
                <Clock size={14} />
                {error.timestamp}
              </div>
            </div>

            <div className="flex-shrink-0 self-center">
              <button className="p-2 text-gray-400 group-hover:text-blue-600 transition-colors rounded-full hover:bg-blue-50">
                <ChevronRight size={20} />
              </button>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
