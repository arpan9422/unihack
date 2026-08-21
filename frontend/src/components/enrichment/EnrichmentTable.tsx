"use client";

import { useState } from "react";
import { MoreVertical } from "lucide-react";

interface EnrichmentRow {
  productId: string;
  productTitle: string;
  field: string;
  currentValue: string;
  suggestion: string;
  priority: "High" | "Medium" | "Low";
  action: "Enrich" | "Review";
}

const MISSING_FIELDS: EnrichmentRow[] = [
  { productId: "PRD-78291", productTitle: "Stainless Steel Ball Valve", field: "Weight", currentValue: "–", suggestion: "Search technical datasheets for weight information", priority: "High", action: "Enrich" },
  { productId: "PRD-78288", productTitle: "DIN 933 Hex Bolt", field: "Coating", currentValue: "–", suggestion: "Look for coating / finish specs in catalog", priority: "Medium", action: "Enrich" },
  { productId: "PRD-78290", productTitle: "Gate Valve – Cast Iron", field: "Operating Torque", currentValue: "–", suggestion: "Find torque values from manufacturer docs", priority: "Medium", action: "Enrich" },
  { productId: "PRD-78287", productTitle: "SS 304 Flange", field: "Standards", currentValue: "ASME B16.5 (Low conf.)", suggestion: "Verify standard compliance from official source", priority: "High", action: "Review" },
];

const LOW_CONFIDENCE: EnrichmentRow[] = [
  { productId: "PRD-78294", productTitle: "Centrifugal Pump X-1000", field: "Flow Rate", currentValue: "50 GPM (Low conf.)", suggestion: "Cross-check flow rate against pump curve data", priority: "High", action: "Review" },
  { productId: "PRD-78292", productTitle: "Heavy Duty Actuator Series A", field: "Voltage", currentValue: "24V DC (Low conf.)", suggestion: "Verify voltage rating from electrical specs sheet", priority: "Medium", action: "Enrich" },
];

const CONFLICTS: EnrichmentRow[] = [
  { productId: "PRD-78292", productTitle: "Heavy Duty Actuator Series A", field: "Voltage", currentValue: "24V DC vs 120V AC", suggestion: "Conflicting values found in Spec Sheet and Website", priority: "High", action: "Review" },
  { productId: "PRD-78291", productTitle: "Stainless Steel Ball Valve", field: "Pressure Rating", currentValue: "1000 PSI vs 1500 PSI", suggestion: "Verify pressure rating from primary datasheet", priority: "High", action: "Review" },
  { productId: "PRD-78289", productTitle: "PVC Pipe Schedule 40", field: "Max Temp", currentValue: "60°C vs 140°F", suggestion: "Standardize temperature units and verify value", priority: "Medium", action: "Enrich" },
];

const tabs = [
  { id: "missing", label: "Missing Fields", count: 12, data: MISSING_FIELDS },
  { id: "low", label: "Low Confidence", count: 7, data: LOW_CONFIDENCE },
  { id: "conflicts", label: "Conflicts", count: 3, data: CONFLICTS },
];

export function EnrichmentTable() {
  const [activeTab, setActiveTab] = useState("missing");
  const activeData = tabs.find(t => t.id === activeTab)?.data ?? [];

  return (
    <div className="space-y-4">
      {/* Pill Tabs */}
      <div className="flex gap-2">
        {tabs.map(tab => (
          <button
            key={tab.id}
            onClick={() => setActiveTab(tab.id)}
            className={`px-4 py-2 rounded-full text-sm font-medium transition-colors flex items-center gap-2 border ${
              activeTab === tab.id
                ? "bg-blue-600 text-white border-blue-600"
                : "bg-white text-gray-600 border-gray-300 hover:border-blue-400 hover:text-blue-600"
            }`}
          >
            {tab.label}
            <span className={`text-xs px-1.5 py-0.5 rounded-full font-bold ${
              activeTab === tab.id ? "bg-white/25 text-white" : "bg-gray-100 text-gray-600"
            }`}>{tab.count}</span>
          </button>
        ))}
      </div>

      {/* Table */}
      <div className="w-full overflow-x-auto bg-white rounded-xl shadow-sm border border-gray-200">
        <table className="w-full text-left border-collapse">
          <thead>
            <tr className="border-b border-gray-200 bg-gray-50 text-xs font-semibold text-gray-500 uppercase tracking-wider">
              <th className="px-6 py-3">Product</th>
              <th className="px-6 py-3">Field</th>
              <th className="px-6 py-3">Current Value</th>
              <th className="px-6 py-3">Suggestion / Next Step</th>
              <th className="px-6 py-3">Priority</th>
              <th className="px-6 py-3">Action</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-100 bg-white">
            {activeData.map((row, idx) => (
              <tr key={idx} className="hover:bg-gray-50/50 transition-colors">
                <td className="px-6 py-4">
                  <div className="text-sm font-semibold text-blue-600">{row.productId}</div>
                  <div className="text-xs text-gray-500 mt-0.5">{row.productTitle}</div>
                </td>
                <td className="px-6 py-4 text-sm font-medium text-gray-800">{row.field}</td>
                <td className="px-6 py-4 text-sm text-gray-500">{row.currentValue}</td>
                <td className="px-6 py-4 text-sm text-gray-600 max-w-xs">{row.suggestion}</td>
                <td className="px-6 py-4">
                  <span className={`px-2.5 py-1 rounded text-xs font-semibold ${
                    row.priority === "High" ? "bg-red-100 text-red-700"
                    : row.priority === "Medium" ? "bg-yellow-100 text-yellow-700"
                    : "bg-gray-100 text-gray-600"
                  }`}>{row.priority}</span>
                </td>
                <td className="px-6 py-4">
                  <div className="flex items-center gap-2">
                    <button className={`px-4 py-1.5 rounded text-sm font-semibold transition-colors ${
                      row.action === "Enrich"
                        ? "bg-blue-600 text-white hover:bg-blue-700"
                        : "bg-orange-500 text-white hover:bg-orange-600"
                    }`}>{row.action}</button>
                    <button className="p-1.5 text-gray-400 hover:text-gray-600 rounded">
                      <MoreVertical size={16} />
                    </button>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>

        <div className="px-6 py-3 border-t border-gray-100 flex justify-between items-center text-sm text-gray-500">
          <span>Showing 1 to {activeData.length} of {tabs.find(t => t.id === activeTab)?.count ?? 0} items</span>
          <button className="text-blue-600 hover:text-blue-700 font-medium">View all →</button>
        </div>
      </div>
    </div>
  );
}
