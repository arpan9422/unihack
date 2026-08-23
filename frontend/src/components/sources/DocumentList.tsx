import { SourceDocument } from "@/types";
import { Search, FileText, Image as ImageIcon, Globe } from "lucide-react";

interface DocumentListProps {
  documents: SourceDocument[];
  activeDocumentId: string;
  onSelectDocument: (id: string) => void;
}

export function DocumentList({ documents, activeDocumentId, onSelectDocument }: DocumentListProps) {
  const getIcon = (type: string) => {
    switch (type) {
      case "PDF": return <FileText size={16} className="text-red-500" />;
      case "Image": return <ImageIcon size={16} className="text-blue-500" />;
      case "Web": return <Globe size={16} className="text-emerald-500" />;
      default: return <FileText size={16} className="text-gray-500" />;
    }
  };

  return (
    <div className="bg-white rounded-xl shadow-sm border border-gray-200 h-full flex flex-col overflow-hidden">
      <div className="p-4 border-b border-gray-200 bg-gray-50/50">
        <h2 className="text-lg font-bold text-gray-900 mb-4">Source Documents</h2>
        <div className="relative">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" size={16} />
          <input 
            type="text" 
            placeholder="Search files..." 
            className="w-full pl-9 pr-4 py-2 border border-gray-300 rounded-lg text-sm bg-white focus:outline-none focus:ring-2 focus:ring-blue-500"
          />
        </div>
      </div>
      
      <div className="flex-1 overflow-y-auto p-2 space-y-1">
        {documents.map(doc => (
          <button
            key={doc.id}
            onClick={() => onSelectDocument(doc.id)}
            className={`w-full text-left p-3 rounded-lg flex items-start gap-3 transition-colors ${
              activeDocumentId === doc.id ? "bg-blue-50 border border-blue-200" : "hover:bg-gray-50 border border-transparent"
            }`}
          >
            <div className="w-10 h-14 bg-gray-100 rounded overflow-hidden flex-shrink-0 border border-gray-200">
              <img src={doc.thumbnailUrl} alt="" className="w-full h-full object-cover" />
            </div>
            <div className="flex-1 min-w-0">
              <div className="text-sm font-medium text-gray-900 truncate">{doc.filename}</div>
              <div className="flex items-center gap-2 mt-1">
                {getIcon(doc.type)}
                <span className="text-xs text-gray-500">{doc.type} • {doc.pageCount} page(s)</span>
              </div>
              <div className="text-xs text-gray-400 mt-1">Uploaded {doc.uploadDate}</div>
            </div>
          </button>
        ))}
      </div>
    </div>
  );
}
