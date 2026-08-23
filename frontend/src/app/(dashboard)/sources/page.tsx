"use client";

import { useState, useEffect } from "react";
import { useParams } from "next/navigation";
import { ArrowLeft, ExternalLink, Globe, FileText, Database, RefreshCw } from "lucide-react";
import Link from "next/link";
import { api } from "@/lib/api";

export default function SourcesPage() {
  const { id } = useParams();
  const [sources, setSources] = useState<any[]>([]);
  const [documents, setDocuments] = useState<any[]>([]);
  const [selectedSource, setSelectedSource] = useState<any>(null);
  const [isLoading, setIsLoading] = useState(true);

  const fetchData = async () => {
    if (!id) return;
    setIsLoading(true);
    try {
      const [srcs, docs] = await Promise.all([
        api.getProductSources(id as string).catch(() => []),
        api.getProductDocuments(id as string).catch(() => []),
      ]);
      setSources(srcs);
      setDocuments(docs);
      if (srcs.length > 0) setSelectedSource(srcs[0]);
    } catch (err) {
      console.error(err);
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    if (id) fetchData();
  }, [id]);

  const getSourceIcon = (type: string) => {
    switch (type) {
      case 'MANUFACTURER_WEBSITE':
      case 'DISTRIBUTOR_WEBSITE':
      case 'AGGREGATOR': return <Globe size={16} className="text-blue-500" />;
      case 'DATASHEET_PDF':
      case 'USER_MANUAL': return <FileText size={16} className="text-red-500" />;
      case 'CATALOGUE_CSV': return <Database size={16} className="text-green-500" />;
      default: return <FileText size={16} className="text-gray-500" />;
    }
  };

  const getSourceTypeLabel = (type: string) => {
    return type?.replace(/_/g, ' ').toLowerCase().replace(/\b\w/g, l => l.toUpperCase()) || 'Unknown';
  };

  return (
    <div className="flex flex-col h-[calc(100vh-8rem)]">
      <div className="flex items-center justify-between px-6 py-3 bg-white border-b border-gray-200 flex-shrink-0">
        <div className="flex items-center gap-4">
          <Link href={`/products/${id}`} className="flex items-center gap-1.5 text-sm text-indigo-600 hover:text-indigo-700 font-medium">
            <ArrowLeft size={15} />
            Back
          </Link>
          <div className="flex items-center gap-2">
            <span className="text-sm font-medium text-gray-700">Sources & Documents</span>
            <span className="bg-gray-100 text-gray-600 text-xs font-bold px-2 py-0.5 rounded-full">{sources.length}</span>
          </div>
        </div>
        <button
          onClick={fetchData}
          className="flex items-center gap-2 px-3 py-2 text-sm font-medium text-gray-700 hover:bg-gray-100 rounded-lg transition-colors"
        >
          <RefreshCw size={15} className={isLoading ? "animate-spin" : ""} />
          Refresh
        </button>
      </div>

      <div className="flex flex-1 overflow-hidden bg-gray-50">
        {/* Sources List */}
        <div className="w-80 flex-shrink-0 bg-white border-r border-gray-200 flex flex-col overflow-hidden">
          <div className="p-4 border-b border-gray-200">
            <h2 className="text-lg font-bold text-gray-900 mb-3">Sources</h2>
          </div>
          
          <div className="flex-1 overflow-y-auto p-2 space-y-1">
            {isLoading ? (
              <div className="p-8 flex justify-center">
                <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-indigo-600"></div>
              </div>
            ) : sources.length === 0 ? (
              <div className="p-8 text-center text-gray-500 text-sm">
                <p className="font-medium text-gray-900 mb-1">No sources found</p>
                <p>Run an enrichment job to discover sources</p>
              </div>
            ) : (
              sources.map((source) => (
                <button
                  key={source.id}
                  onClick={() => setSelectedSource(source)}
                  className={`w-full text-left p-3 rounded-lg flex items-start gap-3 transition-colors ${
                    selectedSource?.id === source.id
                      ? "bg-indigo-50 border border-indigo-200"
                      : "hover:bg-gray-50 border border-transparent"
                  }`}
                >
                  <div className="w-10 h-10 bg-gray-100 rounded-lg flex items-center justify-center flex-shrink-0">
                    {getSourceIcon(source.sourceType)}
                  </div>
                  <div className="flex-1 min-w-0">
                    <div className="text-sm font-medium text-gray-900 truncate">{source.title || source.domainName || 'Untitled Source'}</div>
                    <div className="text-xs text-gray-500 mt-0.5">{getSourceTypeLabel(source.sourceType)}</div>
                    {source.reliabilityScore && (
                      <div className="flex items-center gap-1 mt-1">
                        <div className="w-16 h-1 bg-gray-200 rounded-full overflow-hidden">
                          <div className="h-full bg-green-500 rounded-full" style={{ width: `${source.reliabilityScore * 100}%` }} />
                        </div>
                        <span className="text-xs text-gray-500">{Math.round(source.reliabilityScore * 100)}%</span>
                      </div>
                    )}
                  </div>
                </button>
              ))
            )}
          </div>
        </div>

        {/* Detail Panel */}
        <div className="flex-1 overflow-auto p-6">
          {selectedSource ? (
            <div className="bg-white rounded-xl shadow-sm border border-gray-200 p-6 max-w-2xl mx-auto">
              <div className="flex items-start justify-between mb-6">
                <div>
                  <h3 className="text-lg font-bold text-gray-900">{selectedSource.title || selectedSource.domainName}</h3>
                  <p className="text-sm text-gray-500 mt-1">{getSourceTypeLabel(selectedSource.sourceType)}</p>
                </div>
                {selectedSource.sourceUrl && (
                  <a
                    href={selectedSource.sourceUrl}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="flex items-center gap-1.5 px-3 py-2 text-sm font-medium text-indigo-600 hover:bg-indigo-50 rounded-lg transition-colors"
                  >
                    <ExternalLink size={14} />
                    Visit Source
                  </a>
                )}
              </div>

              <div className="space-y-4">
                <div className="grid grid-cols-2 gap-4">
                  <div className="bg-gray-50 rounded-lg p-4">
                    <div className="text-xs font-semibold text-gray-500 uppercase tracking-wider mb-1">Source Type</div>
                    <div className="text-sm font-medium text-gray-900">{getSourceTypeLabel(selectedSource.sourceType)}</div>
                  </div>
                  <div className="bg-gray-50 rounded-lg p-4">
                    <div className="text-xs font-semibold text-gray-500 uppercase tracking-wider mb-1">Domain</div>
                    <div className="text-sm font-medium text-gray-900">{selectedSource.domainName || '-'}</div>
                  </div>
                  <div className="bg-gray-50 rounded-lg p-4">
                    <div className="text-xs font-semibold text-gray-500 uppercase tracking-wider mb-1">Reliability Score</div>
                    <div className="text-sm font-medium text-gray-900">
                      {selectedSource.reliabilityScore ? `${Math.round(selectedSource.reliabilityScore * 100)}%` : '-'}
                    </div>
                  </div>
                  <div className="bg-gray-50 rounded-lg p-4">
                    <div className="text-xs font-semibold text-gray-500 uppercase tracking-wider mb-1">Trust Score</div>
                    <div className="text-sm font-medium text-gray-900">
                      {selectedSource.trustScore || '-'}
                    </div>
                  </div>
                </div>

                {selectedSource.url && (
                  <div className="bg-gray-50 rounded-lg p-4">
                    <div className="text-xs font-semibold text-gray-500 uppercase tracking-wider mb-1">URL</div>
                    <a href={selectedSource.url} target="_blank" rel="noopener noreferrer" className="text-sm text-indigo-600 hover:underline break-all">
                      {selectedSource.url}
                    </a>
                  </div>
                )}

                <div className="bg-gray-50 rounded-lg p-4">
                  <div className="text-xs font-semibold text-gray-500 uppercase tracking-wider mb-1">Discovered</div>
                  <div className="text-sm text-gray-900">{new Date(selectedSource.createdAt).toLocaleDateString()}</div>
                </div>
              </div>
            </div>
          ) : (
            <div className="flex flex-col items-center justify-center h-full text-gray-500">
              <FileText size={48} className="text-gray-300 mb-4" />
              <p className="text-lg font-medium text-gray-900 mb-1">Select a source</p>
              <p className="text-sm">Click on a source to view its details</p>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
