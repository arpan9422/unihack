import { QualityMetrics } from "@/components/validation/QualityMetrics";
import { ValidationCharts } from "@/components/validation/ValidationCharts";

export default function ValidationPage() {
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-gray-900">Validation Dashboard</h1>
        <p className="text-gray-500 mt-1">Monitor data quality and confidence across your product catalog</p>
      </div>

      <QualityMetrics />

      <ValidationCharts />
    </div>
  );
}
