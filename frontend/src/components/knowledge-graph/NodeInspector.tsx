import { GraphNode } from "@/types";
import { Package, Hash, FileText, ExternalLink } from "lucide-react";
import { ProgressBar } from "@/components/ui/ProgressBar";

interface NodeInspectorProps {
  node: GraphNode | null;
}

export function NodeInspector({ node }: NodeInspectorProps) {
  if (!node) {
    return (
      <div className="bg-white rounded-xl shadow-sm border border-gray-200 p-6 h-full flex flex-col items-center justify-center text-center text-gray-500">
        <div className="w-16 h-16 bg-gray-100 rounded-full flex items-center justify-center mb-4 text-gray-400">
          <Hash size={24} />
        </div>
        <p>Select a node on the canvas to view its details and extraction trace.</p>
      </div>
    );
  }

  return (
    <div className="bg-white rounded-xl shadow-sm border border-gray-200 h-full flex flex-col">
      <div className="p-6 border-b border-gray-200 flex items-start gap-4">
        <div className={`w-12 h-12 rounded-lg flex items-center justify-center text-white flex-shrink-0 ${
          node.type === "Product" ? "bg-blue-600" : node.type === "Attribute" ? "bg-blue-400" : "bg-emerald-500"
        }`}>
          {node.type === "Product" && <Package size={24} />}
          {node.type === "Attribute" && <Hash size={24} />}
          {node.type === "Source" && <FileText size={24} />}
        </div>
        <div>
          <div className="text-sm font-medium text-gray-500 mb-1">{node.type} Node</div>
          <h2 className="text-xl font-bold text-gray-900 leading-tight">{node.label}</h2>
          <div className="text-xs text-gray-400 mt-2">ID: {node.id}</div>
        </div>
      </div>

      <div className="p-6 flex-1 space-y-6">
        {node.confidence !== undefined && (
          <div>
            <h3 className="text-sm font-semibold text-gray-900 mb-3">AI Extraction Confidence</h3>
            <ProgressBar value={node.confidence} />
          </div>
        )}

        {node.type === "Source" && (
          <div>
            <h3 className="text-sm font-semibold text-gray-900 mb-3">Document Actions</h3>
            <button className="w-full px-4 py-2 bg-gray-50 border border-gray-200 rounded-lg text-sm font-medium text-gray-700 hover:bg-gray-100 transition-colors flex items-center justify-center gap-2">
              <ExternalLink size={16} />
              Open Source Document
            </button>
          </div>
        )}

        <div>
          <h3 className="text-sm font-semibold text-gray-900 mb-2">Properties</h3>
          <div className="bg-gray-50 rounded-lg p-4 space-y-3">
            <div className="flex justify-between text-sm">
              <span className="text-gray-500">Created</span>
              <span className="text-gray-900 font-medium">Aug 21, 2026</span>
            </div>
            <div className="flex justify-between text-sm">
              <span className="text-gray-500">Last Verified</span>
              <span className="text-gray-900 font-medium">Just now</span>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
