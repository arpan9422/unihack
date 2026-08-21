import { ExtractionHighlight } from "@/types";
import { ProgressBar } from "@/components/ui/ProgressBar";
import { Check, X } from "lucide-react";

interface ExtractionTraceProps {
  highlights: ExtractionHighlight[];
  activeHighlightId: string | null;
  onSelectHighlight: (id: string) => void;
}

export function ExtractionTrace({ highlights, activeHighlightId, onSelectHighlight }: ExtractionTraceProps) {
  return (
    <div className="bg-white rounded-xl shadow-sm border border-gray-200 h-full flex flex-col overflow-hidden">
      <div className="p-4 border-b border-gray-200 bg-gray-50/50">
        <h2 className="text-lg font-bold text-gray-900 mb-1">Extraction Trace</h2>
        <p className="text-xs text-gray-500">AI data points extracted from this document</p>
      </div>
      
      <div className="flex-1 overflow-y-auto divide-y divide-gray-100">
        {highlights.map((h) => (
          <div 
            key={h.id}
            onClick={() => onSelectHighlight(h.id)}
            className={`p-4 cursor-pointer transition-colors ${
              activeHighlightId === h.id ? "bg-blue-50/50 border-l-2 border-l-blue-500" : "hover:bg-gray-50 border-l-2 border-l-transparent"
            }`}
          >
            <div className="flex justify-between items-start mb-2">
              <div className="font-semibold text-gray-900 text-sm">{h.fieldName}</div>
              <div className="text-xs text-gray-400">Page {h.pageNumber}</div>
            </div>
            
            <div className="bg-white border border-gray-200 rounded p-2 text-sm text-gray-800 mb-3 font-medium font-mono shadow-sm">
              {h.extractedValue}
            </div>
            
            <div className="mb-4">
              <div className="text-xs text-gray-500 mb-1 flex justify-between">
                <span>AI Confidence</span>
              </div>
              <ProgressBar value={h.confidence} />
            </div>

            <div className="flex gap-2">
              <button className="flex-1 px-3 py-1.5 border border-red-200 text-red-600 bg-red-50 hover:bg-red-100 rounded text-xs font-medium flex items-center justify-center gap-1 transition-colors">
                <X size={14} /> Reject
              </button>
              <button className="flex-1 px-3 py-1.5 border border-green-200 text-green-700 bg-green-50 hover:bg-green-100 rounded text-xs font-medium flex items-center justify-center gap-1 transition-colors">
                <Check size={14} /> Approve
              </button>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
