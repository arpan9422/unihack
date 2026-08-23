"use client";

import { GraphNode, GraphEdge } from "@/types";
import { Package, Hash, FileText } from "lucide-react";

interface GraphCanvasProps {
  nodes: GraphNode[];
  edges: GraphEdge[];
  onNodeSelect: (node: GraphNode | null) => void;
  selectedNodeId?: string;
}

export function GraphCanvas({ nodes, edges, onNodeSelect, selectedNodeId }: GraphCanvasProps) {
  
  const getNodeIcon = (type: string) => {
    switch (type) {
      case "Product": return <Package size={24} className="text-white" />;
      case "Attribute": return <Hash size={20} className="text-blue-600" />;
      case "Source": return <FileText size={20} className="text-emerald-600" />;
      default: return null;
    }
  };

  const getNodeStyle = (node: GraphNode) => {
    const isSelected = node.id === selectedNodeId;
    let baseStyle = "absolute transform -translate-x-1/2 -translate-y-1/2 rounded-full flex items-center justify-center cursor-pointer shadow-md transition-all hover:scale-110 hover:shadow-lg ";
    
    if (isSelected) {
      baseStyle += "ring-4 ring-offset-2 ring-blue-400 z-20 ";
    } else {
      baseStyle += "z-10 ";
    }

    switch (node.type) {
      case "Product": return baseStyle + "w-16 h-16 bg-blue-600";
      case "Attribute": return baseStyle + "w-12 h-12 bg-white border-2 border-blue-200";
      case "Source": return baseStyle + "w-12 h-12 bg-white border-2 border-emerald-200";
      default: return baseStyle;
    }
  };

  return (
    <div className="relative w-full h-[600px] bg-gray-50 rounded-xl border border-gray-200 overflow-hidden" onClick={() => onNodeSelect(null)}>
      
      {/* Background Grid Pattern */}
      <div className="absolute inset-0 opacity-20 pointer-events-none" style={{ backgroundImage: 'radial-gradient(#cbd5e1 1px, transparent 1px)', backgroundSize: '24px 24px' }}></div>

      {/* SVG Edges */}
      <svg className="absolute inset-0 w-full h-full pointer-events-none z-0">
        {edges.map((edge) => {
          const source = nodes.find(n => n.id === edge.sourceId);
          const target = nodes.find(n => n.id === edge.targetId);
          if (!source || !target) return null;
          
          return (
            <line
              key={edge.id}
              x1={source.x}
              y1={source.y}
              x2={target.x}
              y2={target.y}
              stroke="#cbd5e1"
              strokeWidth="2"
              strokeDasharray={target.type === "Source" ? "4 4" : "none"}
            />
          );
        })}
      </svg>

      {/* HTML Nodes */}
      {nodes.map((node) => (
        <div 
          key={node.id}
          className={getNodeStyle(node)}
          style={{ left: node.x, top: node.y }}
          onClick={(e) => {
            e.stopPropagation();
            onNodeSelect(node);
          }}
          title={node.label}
        >
          {getNodeIcon(node.type)}
          
          {/* Label Tooltip below node */}
          <div className="absolute top-full mt-2 bg-white px-2 py-1 rounded text-xs font-medium text-gray-700 shadow border border-gray-100 pointer-events-none whitespace-nowrap">
            {node.label}
          </div>
        </div>
      ))}
      
    </div>
  );
}
