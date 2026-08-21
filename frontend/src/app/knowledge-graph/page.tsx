"use client";

import { useState } from "react";
import { Maximize2 } from "lucide-react";

interface EllipseNode {
  id: string;
  label: string;
  value: string;
  type: "Product" | "Category" | "Attribute" | "Standard";
  x: number;
  y: number;
}

interface Edge {
  from: string;
  to: string;
}

const NODES: EllipseNode[] = [
  { id: "n-product", label: "Stainless Steel", value: "Ball Valve [PRD-78291]", type: "Product", x: 490, y: 295 },
  { id: "n-cat", label: "Valves >", value: "Ball Valves", type: "Category", x: 295, y: 305 },
  { id: "n-material", label: "Material", value: "SS 316", type: "Attribute", x: 355, y: 175 },
  { id: "n-pressure", label: "Pressure Rating", value: "1000 PSI", type: "Attribute", x: 645, y: 175 },
  { id: "n-temp", label: "Temperature Range", value: "20°C to 180°C", type: "Attribute", x: 750, y: 295 },
  { id: "n-actuation", label: "Actuation", value: "Manual (Lever)", type: "Attribute", x: 355, y: 415 },
  { id: "n-endconn", label: "End Connection", value: "Threaded (NPT)", type: "Attribute", x: 680, y: 415 },
  { id: "n-sizerange", label: "Size Range", value: "1/2\" – 4\"", type: "Attribute", x: 515, y: 475 },
  { id: "n-asme", label: "ASME B16.34", value: "", type: "Standard", x: 415, y: 475 },
  { id: "n-iso", label: "ISO 17292", value: "", type: "Standard", x: 545, y: 535 },
];

const EDGES: Edge[] = [
  { from: "n-product", to: "n-cat" },
  { from: "n-product", to: "n-material" },
  { from: "n-product", to: "n-pressure" },
  { from: "n-product", to: "n-temp" },
  { from: "n-product", to: "n-actuation" },
  { from: "n-product", to: "n-endconn" },
  { from: "n-product", to: "n-sizerange" },
  { from: "n-product", to: "n-asme" },
  { from: "n-product", to: "n-iso" },
];

const TYPE_COLORS: Record<string, { bg: string; border: string; text: string }> = {
  Product:   { bg: "#7c3aed", border: "#6d28d9", text: "#ffffff" },
  Category:  { bg: "#bfdbfe", border: "#93c5fd", text: "#1e40af" },
  Attribute: { bg: "#d1fae5", border: "#6ee7b7", text: "#065f46" },
  Standard:  { bg: "#fef3c7", border: "#fcd34d", text: "#92400e" },
};

const LEGEND = [
  { type: "Product", color: "#7c3aed" },
  { type: "Category", color: "#93c5fd" },
  { type: "Attribute", color: "#6ee7b7" },
  { type: "Standard", color: "#fcd34d" },
];

export default function KnowledgeGraphPage() {
  const [selected, setSelected] = useState<string | null>(null);

  return (
    <div className="space-y-4">
      <div className="flex justify-between items-center">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Knowledge Graph</h1>
          <p className="text-gray-500 mt-1">Product relationships and attribute connections</p>
        </div>
        <button className="flex items-center gap-2 px-3 py-2 border border-gray-300 bg-white rounded-lg text-sm font-medium text-gray-700 hover:bg-gray-50 transition-colors shadow-sm">
          <Maximize2 size={15} />
          Expand
        </button>
      </div>

      <div className="bg-white rounded-xl shadow-sm border border-gray-200 overflow-hidden">
        {/* Legend */}
        <div className="px-6 py-3 border-b border-gray-100 flex gap-6">
          {LEGEND.map(l => (
            <div key={l.type} className="flex items-center gap-2 text-sm text-gray-600">
              <span className="w-3 h-3 rounded-full" style={{ backgroundColor: l.color }}></span>
              {l.type}
            </div>
          ))}
        </div>

        {/* Canvas */}
        <div className="relative w-full" style={{ height: 580 }}>
          <svg className="absolute inset-0 w-full h-full pointer-events-none" viewBox="0 0 1024 580" preserveAspectRatio="xMidYMid meet">
            {/* Edges */}
            {EDGES.map((e, i) => {
              const from = NODES.find(n => n.id === e.from)!;
              const to = NODES.find(n => n.id === e.to)!;
              return (
                <line
                  key={i}
                  x1={from.x} y1={from.y}
                  x2={to.x} y2={to.y}
                  stroke="#cbd5e1"
                  strokeWidth={1.5}
                  strokeDasharray="5 4"
                />
              );
            })}
          </svg>

          {/* Nodes as absolutely positioned ellipses */}
          <svg className="absolute inset-0 w-full h-full" viewBox="0 0 1024 580" preserveAspectRatio="xMidYMid meet">
            {NODES.map(node => {
              const colors = TYPE_COLORS[node.type];
              const isProduct = node.type === "Product";
              const rx = isProduct ? 72 : 62;
              const ry = isProduct ? 38 : 30;
              const isSelected = selected === node.id;

              return (
                <g
                  key={node.id}
                  onClick={() => setSelected(isSelected ? null : node.id)}
                  style={{ cursor: "pointer" }}
                >
                  <ellipse
                    cx={node.x} cy={node.y}
                    rx={rx} ry={ry}
                    fill={colors.bg}
                    stroke={isSelected ? "#2563eb" : colors.border}
                    strokeWidth={isSelected ? 2.5 : 1.5}
                    filter={isSelected ? "drop-shadow(0 0 6px rgba(37,99,235,0.5))" : undefined}
                  />
                  <text
                    x={node.x} y={node.value ? node.y - 7 : node.y + 5}
                    textAnchor="middle"
                    fontSize={isProduct ? 12 : 11}
                    fontWeight={isProduct ? "700" : "600"}
                    fill={colors.text}
                  >
                    {node.label}
                  </text>
                  {node.value && (
                    <text
                      x={node.x} y={node.y + 10}
                      textAnchor="middle"
                      fontSize={10}
                      fill={colors.text}
                      opacity={0.85}
                    >
                      {node.value}
                    </text>
                  )}
                </g>
              );
            })}
          </svg>
        </div>
      </div>
    </div>
  );
}
