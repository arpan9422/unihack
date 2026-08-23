"use client";

import { useState } from "react";
import { MoreVertical, AlertTriangle, CheckCircle, XCircle, Info } from "lucide-react";

interface EnrichmentTableProps {
  attributes?: any[];
  conflicts?: any[];
}

export function EnrichmentTable({ attributes = [], conflicts = [] }: EnrichmentTableProps) {
  const [activeTab, setActiveTab] = useState("missing");

  const missingFields = attributes.filter(a => !a.valueText && !a.valueNumber);
  const lowConfidence = attributes.filter(a => a.confidence && a.confidence < 0.7);
  const verified = attributes.filter(a => a.validationStatus === 'PASSED' || a.confidence >= 0.8);

  const tabs = [
    { id: "missing", label: "Missing Fields", count: missingFields.length, data: missingFields },
    { id: "low", label: "Low Confidence", count: lowConfidence.length, data: lowConfidence },
    { id: "conflicts", label: "Conflicts", count: conflicts.length, data: conflicts },
  ];

  const activeData = tabs.find(t => t.id === activeTab)?.data ?? [];

  return (
    <div className="space-y-4">
      <div className="flex gap-2">
        {tabs.map(tab => (
          <button
            key={tab.id}
            onClick={() => setActiveTab(tab.id)}
            className={`px-4 py-2 rounded-full text-sm font-medium transition-colors flex items-center gap-2 border ${
              activeTab === tab.id
                ? "bg-indigo-600 text-white border-indigo-600"
                : "bg-white text-gray-600 border-gray-300 hover:border-indigo-400 hover:text-indigo-600"
            }`}
          >
            {tab.label}
            <span className={`text-xs px-1.5 py-0.5 rounded-full font-bold ${
              activeTab === tab.id ? "bg-white/25 text-white" : "bg-gray-100 text-gray-600"
            }`}>{tab.count}</span>
          </button>
        ))}
      </div>

      <div className="w-full overflow-x-auto bg-white rounded-xl shadow-sm border border-gray-200">
        <table className="w-full text-left border-collapse">
          <thead>
            <tr className="border-b border-gray-200 bg-gray-50 text-xs font-semibold text-gray-500 uppercase tracking-wider">
              <th className="px-6 py-3">Attribute</th>
              <th className="px-6 py-3">Current Value</th>
              <th className="px-6 py-3">Confidence</th>
              <th className="px-6 py-3">Status</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-100 bg-white">
            {activeTab === 'missing' && missingFields.map((attr: any) => (
              <tr key={attr.id} className="hover:bg-gray-50/50 transition-colors">
                <td className="px-6 py-4 text-sm font-medium text-gray-900">{attr.attributeName}</td>
                <td className="px-6 py-4 text-sm text-gray-400 italic">No value</td>
                <td className="px-6 py-4 text-sm text-gray-400">-</td>
                <td className="px-6 py-4"><span className="px-2 py-1 rounded text-xs font-medium bg-amber-100 text-amber-700">Missing</span></td>
              </tr>
            ))}
            {activeTab === 'low' && lowConfidence.map((attr: any) => (
              <tr key={attr.id} className="hover:bg-gray-50/50 transition-colors">
                <td className="px-6 py-4 text-sm font-medium text-gray-900">{attr.attributeName}</td>
                <td className="px-6 py-4 text-sm text-gray-600">{attr.valueText || attr.valueNumber || '-'}</td>
                <td className="px-6 py-4">
                  <div className="flex items-center gap-2">
                    <div className="w-20 h-1.5 bg-gray-200 rounded-full overflow-hidden">
                      <div className="h-full bg-amber-400 rounded-full" style={{ width: `${(attr.confidence || 0) * 100}%` }} />
                    </div>
                    <span className="text-xs font-bold text-amber-600">{Math.round((attr.confidence || 0) * 100)}%</span>
                  </div>
                </td>
                <td className="px-6 py-4"><span className="px-2 py-1 rounded text-xs font-medium bg-amber-100 text-amber-700">Low</span></td>
              </tr>
            ))}
            {activeTab === 'conflicts' && conflicts.map((conflict: any) => (
              <tr key={conflict.id} className="hover:bg-gray-50/50 transition-colors">
                <td className="px-6 py-4 text-sm font-medium text-gray-900">{conflict.attributeName}</td>
                <td className="px-6 py-4 text-sm text-gray-600">{conflict.description || 'Multiple values found'}</td>
                <td className="px-6 py-4">-</td>
                <td className="px-6 py-4"><span className="px-2 py-1 rounded text-xs font-medium bg-red-100 text-red-700">{conflict.status}</span></td>
              </tr>
            ))}
          </tbody>
        </table>
        {activeData.length === 0 && (
          <div className="p-8 text-center text-gray-500 text-sm">
            <CheckCircle size={24} className="text-emerald-400 mx-auto mb-2" />
            <p className="font-medium text-gray-900">No items in this category</p>
          </div>
        )}
        <div className="px-6 py-3 border-t border-gray-100 text-sm text-gray-500">
          Showing {activeData.length} items
        </div>
      </div>
    </div>
  );
}
