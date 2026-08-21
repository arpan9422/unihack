"use client";

import { useState } from "react";
import { ArrowLeft, ZoomIn, ZoomOut, AlignJustify, Grid2x2 } from "lucide-react";

const PAGES = [1, 2, 3, 4];

const PAGE_DATA: Record<number, { highlighted: string; rows: { param: string; value: string; highlight?: boolean }[] }> = {
  1: {
    highlighted: "…SS 316 is the primary body material, meeting ASTM A351 CF8M casting standards…",
    rows: [
      { param: "Body Material", value: "SS 316" },
      { param: "End Connection", value: "Threaded (NPT)" },
      { param: "Temperature Range", value: "-20°C to 180°C" },
      { param: "Actuation", value: "Manual (Lever)" },
      { param: "Size Range", value: '1/2" to 4"' },
    ],
  },
  2: {
    highlighted: "…The valve is rated for a maximum pressure of 1000 PSI (WOG) at 100°F…",
    rows: [
      { param: "Body Material", value: "SS 316" },
      { param: "Pressure Rating", value: "1000 PSI", highlight: true },
      { param: "Temperature Range", value: "-20°C to 180°C" },
      { param: "End Connection", value: "Threaded (NPT)" },
      { param: "Size Range", value: '1/2" to 4"' },
      { param: "Actuation", value: "Manual (Lever)" },
    ],
  },
  3: {
    highlighted: "…Compliance with ISO 17292 and ASME B16.34 for ball valves in industrial service…",
    rows: [
      { param: "Standards", value: "ISO 17292, ASME B16.34" },
      { param: "Testing", value: "API 598" },
      { param: "Fire Safe", value: "API 607" },
    ],
  },
  4: {
    highlighted: "…Available in full port design with Cv values ranging from 1.2 to 640…",
    rows: [
      { param: "Port", value: "Full Port" },
      { param: "Cv Range", value: "1.2 – 640" },
      { param: "Stem", value: "Anti-blowout" },
    ],
  },
};

export default function SourcesPage() {
  const [activePage, setActivePage] = useState(2);
  const data = PAGE_DATA[activePage] ?? PAGE_DATA[2];

  return (
    <div className="flex flex-col h-[calc(100vh-8rem)]">
      {/* Header */}
      <div className="flex items-center justify-between px-6 py-3 bg-white border-b border-gray-200 flex-shrink-0">
        <div className="flex items-center gap-4">
          <button className="flex items-center gap-1.5 text-sm text-blue-600 hover:text-blue-700 font-medium">
            <ArrowLeft size={15} />
            Back
          </button>
          <div className="flex items-center gap-2">
            <span className="bg-red-600 text-white text-xs font-bold px-2 py-0.5 rounded">PDF</span>
            <span className="text-sm font-medium text-gray-700">flowmate_ball_valve_catalog.pdf</span>
          </div>
        </div>
        <div className="flex items-center gap-3">
          <div className="flex items-center gap-1 text-sm text-gray-600">
            <button className="p-1 hover:bg-gray-100 rounded">‹</button>
            <span>Page {activePage} of {PAGES.length * 7}</span>
            <button className="p-1 hover:bg-gray-100 rounded">›</button>
          </div>
        </div>
        <div className="flex items-center gap-1">
          <button className="p-2 hover:bg-gray-100 rounded text-gray-600"><ZoomIn size={18} /></button>
          <button className="p-2 hover:bg-gray-100 rounded text-gray-600"><ZoomOut size={18} /></button>
          <button className="p-2 hover:bg-gray-100 rounded text-gray-600"><AlignJustify size={18} /></button>
          <button className="p-2 hover:bg-gray-100 rounded text-gray-600"><Grid2x2 size={18} /></button>
        </div>
      </div>

      {/* Body */}
      <div className="flex flex-1 overflow-hidden bg-gray-100">
        {/* Page Thumbnail Strip */}
        <div className="w-20 flex-shrink-0 bg-gray-50 border-r border-gray-200 flex flex-col items-center py-4 gap-3 overflow-y-auto">
          {PAGES.map(p => (
            <button
              key={p}
              onClick={() => setActivePage(p)}
              className={`flex flex-col items-center gap-1 group`}
            >
              <div className={`w-12 h-16 rounded border-2 transition-colors ${
                activePage === p ? "border-blue-500 bg-white shadow-md" : "border-gray-300 bg-white hover:border-blue-300"
              } flex items-center justify-center`}>
                <div className="w-9 h-12 flex flex-col gap-1 p-1">
                  <div className="h-1 bg-gray-200 rounded w-full"></div>
                  <div className="h-1 bg-gray-200 rounded w-3/4"></div>
                  <div className="h-1 bg-gray-300 rounded w-full"></div>
                  <div className="h-1 bg-gray-200 rounded w-5/6"></div>
                  <div className="h-1 bg-gray-200 rounded w-full"></div>
                  <div className="h-1 bg-yellow-200 rounded w-full"></div>
                </div>
              </div>
              <span className="text-xs text-gray-400">p.{p}</span>
            </button>
          ))}
        </div>

        {/* Document Viewer */}
        <div className="flex-1 overflow-auto flex justify-center py-8 px-6">
          <div className="bg-white shadow-xl border border-gray-200 rounded w-full max-w-2xl" style={{ minHeight: 600 }}>
            <div className="p-10">
              <h2 className="text-xl font-bold text-gray-800 uppercase mb-1">2. Specifications</h2>
              <div className="border-b border-gray-300 mb-4"></div>

              {/* Spec Table */}
              <table className="w-full text-sm border-collapse">
                <thead>
                  <tr className="bg-gray-100">
                    <th className="px-4 py-2 text-left font-semibold text-gray-700 border border-gray-200 w-1/2">Parameter</th>
                    <th className="px-4 py-2 text-left font-semibold text-gray-700 border border-gray-200">Value</th>
                  </tr>
                </thead>
                <tbody>
                  {data.rows.map((row, i) => (
                    <tr key={i} className={row.highlight ? "bg-yellow-50" : ""}>
                      <td className={`px-4 py-2.5 border border-gray-200 ${row.highlight ? "font-bold text-orange-700" : "text-gray-700"}`}>
                        {row.param}
                      </td>
                      <td className={`px-4 py-2.5 border border-gray-200 ${row.highlight ? "font-bold text-orange-600" : "text-gray-900"}`}>
                        {row.value}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>

              {/* Highlighted Text Box */}
              <div className="mt-6 border border-yellow-300 bg-yellow-50 rounded p-4">
                <div className="text-xs font-bold text-yellow-700 uppercase tracking-widest mb-2">Highlighted Text</div>
                <p className="text-sm text-gray-700 italic">{data.highlighted}</p>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
