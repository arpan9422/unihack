import { ExtractionHighlight } from "@/types";
import { ZoomIn, ZoomOut, Maximize, FileText } from "lucide-react";

interface DocumentViewerProps {
  highlights: ExtractionHighlight[];
  activeHighlightId: string | null;
}

export function DocumentViewer({ highlights, activeHighlightId }: DocumentViewerProps) {
  return (
    <div className="bg-white rounded-xl shadow-sm border border-gray-200 h-full flex flex-col overflow-hidden">
      <div className="p-4 border-b border-gray-200 bg-gray-50/50 flex justify-between items-center">
        <div className="flex items-center gap-2 text-sm font-medium text-gray-700">
          <FileText size={18} className="text-red-500" />
          Spec Sheet v2.pdf
        </div>
        <div className="flex items-center gap-2">
          <button className="p-1.5 rounded text-gray-500 hover:bg-gray-200 transition-colors"><ZoomOut size={18} /></button>
          <span className="text-sm font-medium text-gray-600 w-12 text-center">100%</span>
          <button className="p-1.5 rounded text-gray-500 hover:bg-gray-200 transition-colors"><ZoomIn size={18} /></button>
          <div className="w-px h-4 bg-gray-300 mx-1"></div>
          <button className="p-1.5 rounded text-gray-500 hover:bg-gray-200 transition-colors"><Maximize size={18} /></button>
        </div>
      </div>

      <div className="flex-1 bg-gray-100 overflow-auto p-8 flex justify-center">
        {/* Mock PDF Page */}
        <div className="relative bg-white shadow-lg border border-gray-300" style={{ width: '600px', height: '850px' }}>
          
          {/* Mock Document Content Background */}
          <div className="absolute inset-0 opacity-10 pointer-events-none p-12 space-y-6">
             <div className="h-8 bg-gray-800 w-3/4"></div>
             <div className="h-4 bg-gray-800 w-full mt-12"></div>
             <div className="h-4 bg-gray-800 w-5/6"></div>
             <div className="h-4 bg-gray-800 w-full"></div>
             <div className="h-4 bg-gray-800 w-4/6"></div>
          </div>

          {/* SVG Overlay for Bounding Boxes */}
          <svg className="absolute inset-0 w-full h-full pointer-events-none z-10">
            {highlights.map((h) => (
              <rect
                key={h.id}
                x={`${h.box.x}%`}
                y={`${h.box.y}%`}
                width={`${h.box.width}%`}
                height={`${h.box.height}%`}
                fill={activeHighlightId === h.id ? "rgba(59, 130, 246, 0.2)" : "rgba(250, 204, 21, 0.2)"}
                stroke={activeHighlightId === h.id ? "rgba(59, 130, 246, 0.8)" : "rgba(250, 204, 21, 0.8)"}
                strokeWidth="2"
                className="transition-all duration-300"
              />
            ))}
          </svg>
        </div>
      </div>
    </div>
  );
}
