"use client";

import { useState } from "react";
import { ProductField } from "@/types";
import { Badge } from "@/components/ui/Badge";
import { ProgressBar } from "@/components/ui/ProgressBar";
import { FileText, Edit2 } from "lucide-react";

interface FieldsTableProps {
  fields: ProductField[];
}

type TabKey = "All Fields" | "About" | "Specifications" | "Compliance" | "Commercial";

export function FieldsTable({ fields }: FieldsTableProps) {
  const [activeTab, setActiveTab] = useState<TabKey>("All Fields");

  const tabs: TabKey[] = ["All Fields", "About", "Specifications", "Compliance", "Commercial"];

  const filteredFields = activeTab === "All Fields" 
    ? fields 
    : fields.filter(f => f.group === activeTab);

  return (
    <div className="bg-white rounded-xl shadow-sm border border-gray-200 overflow-hidden">
      {/* Tabs */}
      <div className="flex border-b border-gray-200 bg-gray-50/50 px-2 pt-2">
        {tabs.map(tab => (
          <button
            key={tab}
            onClick={() => setActiveTab(tab)}
            className={`px-6 py-3 text-sm font-medium border-b-2 transition-colors ${
              activeTab === tab 
                ? "border-blue-600 text-blue-600 bg-white rounded-t-lg" 
                : "border-transparent text-gray-500 hover:text-gray-700 hover:bg-gray-100 rounded-t-lg"
            }`}
          >
            {tab}
          </button>
        ))}
      </div>

      {/* Table */}
      <div className="w-full overflow-x-auto">
        <table className="w-full text-left border-collapse">
          <thead>
            <tr className="border-b border-gray-200 bg-gray-50/30 text-xs font-semibold text-gray-500 uppercase tracking-wider">
              <th className="px-6 py-4 w-1/4">Field</th>
              <th className="px-6 py-4 w-1/4">Value</th>
              <th className="px-6 py-4 w-1/6">Confidence</th>
              <th className="px-6 py-4 w-1/6">Source</th>
              <th className="px-6 py-4 w-1/6">Validation Status</th>
              <th className="px-6 py-4 w-12 text-right"></th>
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-100 bg-white">
            {filteredFields.map((field) => (
              <tr key={field.id} className="hover:bg-gray-50/50 transition-colors group">
                <td className="px-6 py-4">
                  <div className="font-medium text-gray-900">{field.name}</div>
                  <div className="text-xs text-gray-400 mt-0.5">{field.group}</div>
                </td>
                <td className="px-6 py-4 text-gray-900">{field.value}</td>
                <td className="px-6 py-4">
                  <ProgressBar value={field.confidence} />
                </td>
                <td className="px-6 py-4">
                  <div className="flex items-center gap-2 text-sm text-blue-600 hover:underline cursor-pointer">
                    <FileText size={14} />
                    {field.source}
                  </div>
                </td>
                <td className="px-6 py-4">
                  <Badge status={field.validationStatus} />
                </td>
                <td className="px-6 py-4 text-right">
                  <button className="text-gray-400 hover:text-blue-600 p-1.5 rounded hover:bg-blue-50 transition-colors opacity-0 group-hover:opacity-100">
                    <Edit2 size={16} />
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      
      {filteredFields.length === 0 && (
        <div className="p-12 text-center text-gray-500 text-sm">
          No fields found for this category.
        </div>
      )}
    </div>
  );
}
