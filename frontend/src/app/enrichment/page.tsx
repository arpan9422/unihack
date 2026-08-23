import { RefreshCw, Plus } from "lucide-react";
import { EnrichmentTable } from "@/components/enrichment/EnrichmentTable";

export default function EnrichmentPage() {
  return (
    <div className="space-y-6">
      <div className="flex justify-between items-center">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Enrichment Queue</h1>
          <p className="text-gray-500 mt-1">Fields that need enrichment or verification</p>
        </div>
        <div className="flex gap-3">
          <button className="px-4 py-2 bg-blue-600 text-white rounded-lg text-sm font-semibold hover:bg-blue-700 transition-colors flex items-center gap-2 shadow-sm">
            <Plus size={16} />
            Auto Enrich All
          </button>
          <button className="px-4 py-2 border border-gray-300 bg-white rounded-lg text-sm font-medium text-gray-700 hover:bg-gray-50 transition-colors flex items-center gap-2 shadow-sm">
            <RefreshCw size={16} />
            Refresh
          </button>
        </div>
      </div>

      <EnrichmentTable />
    </div>
  );
}
