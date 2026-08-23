"use client";

import { useState, useEffect } from "react";
import { useParams } from "next/navigation";
import { Maximize2, RefreshCw, Package, FileText, Database } from "lucide-react";
import { api } from "@/lib/api";

export default function KnowledgeGraphPage() {
  const { id } = useParams();
  const [product, setProduct] = useState<any>(null);
  const [attributes, setAttributes] = useState<any[]>([]);
  const [sources, setSources] = useState<any[]>([]);
  const [conflicts, setConflicts] = useState<any[]>([]);
  const [selected, setSelected] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(true);

  const fetchData = async () => {
    if (!id) return;
    setIsLoading(true);
    try {
      const [prod, attrs, srcs, confs] = await Promise.all([
        api.getProduct(id as string).catch(() => null),
        api.getProductAttributes(id as string).catch(() => []),
        api.getProductSources(id as string).catch(() => []),
        api.getProductConflicts(id as string).catch(() => []),
      ]);
      setProduct(prod);
      setAttributes(attrs);
      setSources(srcs);
      setConflicts(confs);
    } catch (err) {
      console.error(err);
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    if (id) fetchData();
  }, [id]);

  const totalNodes = 1 + attributes.length + sources.length;
  const centerX = 500;
  const centerY = 300;
  const attrRadius = 200;
  const srcRadius = 320;

  const productNode = { id: "product", label: product?.productName || "Product", x: centerX, y: centerY, type: "Product" as const };

  const attrNodes = attributes.slice(0, 8).map((attr, i) => {
    const angle = (i / Math.min(attributes.length, 8)) * 2 * Math.PI - Math.PI / 2;
    return {
      id: `attr-${attr.id}`,
      label: attr.attributeName,
      value: attr.valueText || String(attr.valueNumber || '-'),
      confidence: Math.round((attr.confidence || 0) * 100),
      type: "Attribute" as const,
      x: centerX + attrRadius * Math.cos(angle),
      y: centerY + attrRadius * Math.sin(angle),
    };
  });

  const srcNodes = sources.slice(0, 5).map((src, i) => {
    const angle = (i / Math.min(sources.length, 5)) * 2 * Math.PI - Math.PI / 2;
    return {
      id: `src-${src.id}`,
      label: src.title || src.domainName || 'Source',
      type: "Source" as const,
      x: centerX + srcRadius * Math.cos(angle),
      y: centerY + srcRadius * Math.sin(angle),
    };
  });

  const allNodes = [productNode, ...attrNodes, ...srcNodes];

  const edges = [
    ...attrNodes.map(n => ({ from: "product", to: n.id })),
    ...srcNodes.map(n => ({ from: "product", to: n.id })),
  ];

  const TYPE_COLORS: Record<string, { bg: string; border: string; text: string }> = {
    Product: { bg: "#6366f1", border: "#4f46e5", text: "#ffffff" },
    Attribute: { bg: "#d1fae5", border: "#6ee7b7", text: "#065f46" },
    Source: { bg: "#dbeafe", border: "#93c5fd", text: "#1e40af" },
  };

  const LEGEND = [
    { type: "Product", color: "#6366f1" },
    { type: "Attribute", color: "#6ee7b7" },
    { type: "Source", color: "#93c5fd" },
  ];

  return (
    <div className="space-y-4">
      <div className="flex justify-between items-center">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Knowledge Graph</h1>
          <p className="text-gray-500 mt-1">Product relationships and attribute connections</p>
        </div>
        <div className="flex items-center gap-3">
          <button
            onClick={fetchData}
            className="flex items-center gap-2 px-3 py-2 border border-gray-300 bg-white rounded-lg text-sm font-medium text-gray-700 hover:bg-gray-50 transition-colors shadow-sm"
          >
            <RefreshCw size={15} className={isLoading ? "animate-spin" : ""} />
            Refresh
          </button>
        </div>
      </div>

      <div className="bg-white rounded-xl shadow-sm border border-gray-200 overflow-hidden">
        <div className="px-6 py-3 border-b border-gray-100 flex gap-6 items-center">
          {LEGEND.map(l => (
            <div key={l.type} className="flex items-center gap-2 text-sm text-gray-600">
              <span className="w-3 h-3 rounded-full" style={{ backgroundColor: l.color }}></span>
              {l.type}
            </div>
          ))}
          <span className="text-xs text-gray-400 ml-auto">{allNodes.length} nodes, {edges.length} edges</span>
        </div>

        {isLoading ? (
          <div className="flex justify-center items-center h-[580px]">
            <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-indigo-600"></div>
          </div>
        ) : (
          <div className="relative w-full" style={{ height: 580 }}>
            <svg className="absolute inset-0 w-full h-full pointer-events-none" viewBox="0 0 1000 600" preserveAspectRatio="xMidYMid meet">
              {edges.map((e, i) => {
                const from = allNodes.find(n => n.id === e.from)!;
                const to = allNodes.find(n => n.id === e.to)!;
                if (!from || !to) return null;
                return (
                  <line key={i} x1={from.x} y1={from.y} x2={to.x} y2={to.y} stroke="#e2e8f0" strokeWidth={1.5} strokeDasharray="5 4" />
                );
              })}
            </svg>
            <svg className="absolute inset-0 w-full h-full" viewBox="0 0 1000 600" preserveAspectRatio="xMidYMid meet">
              {allNodes.map(node => {
                const colors = TYPE_COLORS[node.type];
                const isProduct = node.type === "Product";
                const rx = isProduct ? 80 : 60;
                const ry = isProduct ? 35 : 28;
                const isSelected = selected === node.id;
                const nodeWithConf = node as any;

                return (
                  <g key={node.id} onClick={() => setSelected(isSelected ? null : node.id)} style={{ cursor: "pointer" }}>
                    <ellipse
                      cx={node.x} cy={node.y} rx={rx} ry={ry}
                      fill={colors.bg}
                      stroke={isSelected ? "#6366f1" : colors.border}
                      strokeWidth={isSelected ? 2.5 : 1.5}
                      filter={isSelected ? "drop-shadow(0 0 6px rgba(99,102,241,0.5))" : undefined}
                    />
                    <text x={node.x} y={nodeWithConf.value ? node.y - 6 : node.y + 4} textAnchor="middle" fontSize={isProduct ? 12 : 10} fontWeight={isProduct ? "700" : "600"} fill={colors.text}>
                      {node.label.length > 20 ? node.label.substring(0, 18) + '...' : node.label}
                    </text>
                    {nodeWithConf.value && (
                      <text x={node.x} y={node.y + 10} textAnchor="middle" fontSize={9} fill={colors.text} opacity={0.85}>
                        {nodeWithConf.value}
                      </text>
                    )}
                    {nodeWithConf.confidence !== undefined && (
                      <text x={node.x} y={node.y + ry + 14} textAnchor="middle" fontSize={9} fill="#6b7280">
                        {nodeWithConf.confidence}%
                      </text>
                    )}
                  </g>
                );
              })}
            </svg>
          </div>
        )}
      </div>
    </div>
  );
}
