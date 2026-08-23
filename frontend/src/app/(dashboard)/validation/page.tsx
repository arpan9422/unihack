"use client";

import { useState, useEffect } from "react";
import { useParams } from "next/navigation";
import { RefreshCw, AlertTriangle, CheckCircle, XCircle, AlertCircle } from "lucide-react";
import { api } from "@/lib/api";

export default function ValidationPage() {
  const { id } = useParams();
  const [attributes, setAttributes] = useState<any[]>([]);
  const [conflicts, setConflicts] = useState<any[]>([]);
  const [isLoading, setIsLoading] = useState(true);

  const fetchData = async () => {
    if (!id) return;
    setIsLoading(true);
    try {
      const [attrs, confs] = await Promise.all([
        api.getProductAttributes(id as string).catch(() => []),
        api.getProductConflicts(id as string).catch(() => []),
      ]);
      setAttributes(attrs);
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

  const verified = attributes.filter(a => a.validationStatus === 'PASSED');
  const failed = attributes.filter(a => a.validationStatus === 'FAILED');
  const warnings = attributes.filter(a => a.validationStatus === 'WARNING');
  const unchecked = attributes.filter(a => a.validationStatus === 'NOT_CHECKED');
  const avgConfidence = attributes.length > 0
    ? Math.round(attributes.reduce((sum, a) => sum + (a.confidence || 0), 0) / attributes.length * 100)
    : 0;

  const donutData = [
    { label: "Verified", count: verified.length, color: "#10b981" },
    { label: "Warnings", count: warnings.length, color: "#f59e0b" },
    { label: "Failed", count: failed.length, color: "#ef4444" },
    { label: "Unchecked", count: unchecked.length, color: "#d1d5db" },
  ].filter(d => d.count > 0);

  const total = attributes.length || 1;
  let cumAngle = -90;
  const cx = 90, cy = 90, r = 65, innerR = 44;

  function describeArc(startDeg: number, pct: number) {
    const sweep = (pct / 100) * 360;
    const endDeg = startDeg + sweep;
    const toRad = (d: number) => (d * Math.PI) / 180;
    const x1 = cx + r * Math.cos(toRad(startDeg));
    const y1 = cy + r * Math.sin(toRad(startDeg));
    const x2 = cx + r * Math.cos(toRad(endDeg));
    const y2 = cy + r * Math.sin(toRad(endDeg));
    const xi1 = cx + innerR * Math.cos(toRad(endDeg));
    const yi1 = cy + innerR * Math.sin(toRad(endDeg));
    const xi2 = cx + innerR * Math.cos(toRad(startDeg));
    const yi2 = cy + innerR * Math.sin(toRad(startDeg));
    const large = sweep > 180 ? 1 : 0;
    return `M ${x1} ${y1} A ${r} ${r} 0 ${large} 1 ${x2} ${y2} L ${xi1} ${yi1} A ${innerR} ${innerR} 0 ${large} 0 ${xi2} ${yi2} Z`;
  }

  return (
    <div className="space-y-6">
      <div className="flex justify-between items-center">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Validation Dashboard</h1>
          <p className="text-gray-500 mt-1">Monitor data quality and confidence across product attributes</p>
        </div>
        <button
          onClick={fetchData}
          className="flex items-center gap-2 px-4 py-2.5 border border-gray-300 bg-white rounded-lg text-sm font-medium text-gray-700 hover:bg-gray-50 transition-colors"
        >
          <RefreshCw size={16} className={isLoading ? "animate-spin" : ""} />
          Refresh
        </button>
      </div>

      {isLoading ? (
        <div className="p-12 flex justify-center items-center">
          <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-indigo-600"></div>
        </div>
      ) : (
        <>
          {/* Quality Metrics */}
          <div className="grid grid-cols-1 md:grid-cols-4 gap-6">
            <div className="bg-white rounded-xl shadow-sm border border-gray-200 p-6">
              <div className="text-sm font-medium text-gray-500">Total Attributes</div>
              <div className="text-4xl font-bold text-gray-900 mt-2">{attributes.length}</div>
            </div>
            <div className="bg-white rounded-xl shadow-sm border border-gray-200 p-6">
              <div className="text-sm font-medium text-gray-500">Avg Confidence</div>
              <div className="text-4xl font-bold text-indigo-600 mt-2">{avgConfidence}%</div>
            </div>
            <div className="bg-white rounded-xl shadow-sm border border-gray-200 p-6">
              <div className="text-sm font-medium text-gray-500">Verified</div>
              <div className="flex items-baseline gap-2 mt-2">
                <span className="text-4xl font-bold text-green-600">{verified.length}</span>
                <span className="text-lg text-gray-400 font-medium">({attributes.length > 0 ? Math.round(verified.length / total * 100) : 0}%)</span>
              </div>
            </div>
            <div className="bg-white rounded-xl shadow-sm border border-gray-200 p-6">
              <div className="text-sm font-medium text-gray-500">Open Conflicts</div>
              <div className="text-4xl font-bold text-red-600 mt-2">{conflicts.filter(c => c.status === 'OPEN').length}</div>
            </div>
          </div>

          {/* Charts */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            {/* Donut Chart */}
            <div className="bg-white rounded-xl shadow-sm border border-gray-200 p-6">
              <h3 className="text-base font-semibold text-gray-900 mb-4">Validation Status Distribution</h3>
              <div className="flex items-center gap-8">
                <div className="relative flex-shrink-0">
                  <svg width={180} height={180} viewBox="0 0 180 180">
                    {donutData.map((seg) => {
                      const pct = (seg.count / total) * 100;
                      const path = describeArc(cumAngle, pct);
                      cumAngle += (pct / 100) * 360;
                      return <path key={seg.label} d={path} fill={seg.color} />;
                    })}
                    <text x={cx} y={cy - 6} textAnchor="middle" fontSize={22} fontWeight="bold" fill="#111827">{attributes.length}</text>
                    <text x={cx} y={cy + 14} textAnchor="middle" fontSize={11} fill="#6b7280">Total</text>
                  </svg>
                </div>
                <div className="flex-1 space-y-3">
                  {donutData.map(seg => (
                    <div key={seg.label} className="flex justify-between items-center text-sm">
                      <div className="flex items-center gap-2">
                        <span className="w-3 h-3 rounded-full flex-shrink-0" style={{ backgroundColor: seg.color }}></span>
                        <span className="text-gray-600">{seg.label}</span>
                      </div>
                      <div className="flex items-center gap-3">
                        <span className="font-semibold text-gray-900">{seg.count}</span>
                        <span className="text-gray-400 text-xs w-10 text-right">({Math.round(seg.count / total * 100)}%)</span>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            </div>

            {/* Conflicts List */}
            <div className="bg-white rounded-xl shadow-sm border border-gray-200 p-6">
              <h3 className="text-base font-semibold text-gray-900 mb-4">Recent Conflicts</h3>
              {conflicts.length === 0 ? (
                <div className="p-8 text-center text-gray-500">
                  <CheckCircle size={32} className="text-green-400 mx-auto mb-3" />
                  <p className="font-medium text-gray-900">No conflicts found</p>
                  <p className="text-sm">All attributes are consistent</p>
                </div>
              ) : (
                <div className="space-y-3 max-h-[300px] overflow-y-auto">
                  {conflicts.slice(0, 5).map((conflict) => (
                    <div key={conflict.id} className="p-3 bg-gray-50 rounded-lg border border-gray-100">
                      <div className="flex items-center gap-2 mb-1">
                        <AlertTriangle size={14} className="text-yellow-500" />
                        <span className="text-sm font-medium text-gray-900">{conflict.attributeName}</span>
                        <span className={`px-1.5 py-0.5 rounded text-xs font-medium ${
                          conflict.status === 'OPEN' ? 'bg-red-100 text-red-700' : 'bg-green-100 text-green-700'
                        }`}>{conflict.status}</span>
                      </div>
                      <p className="text-xs text-gray-500">{conflict.conflictType?.replace(/_/g, ' ')}</p>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>

          {/* Attributes Table */}
          <div className="bg-white rounded-xl shadow-sm border border-gray-200 overflow-hidden">
            <div className="px-6 py-4 border-b border-gray-200">
              <h3 className="text-lg font-bold text-gray-900">All Attributes</h3>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse">
                <thead>
                  <tr className="border-b border-gray-200 bg-gray-50 text-xs font-semibold text-gray-500 uppercase tracking-wider">
                    <th className="px-6 py-3">Attribute</th>
                    <th className="px-6 py-3">Value</th>
                    <th className="px-6 py-3">Confidence</th>
                    <th className="px-6 py-3">Validation</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-100">
                  {attributes.map((attr) => (
                    <tr key={attr.id} className="hover:bg-gray-50/50 transition-colors">
                      <td className="px-6 py-4 text-sm font-medium text-gray-900">{attr.attributeName}</td>
                      <td className="px-6 py-4 text-sm text-gray-600">{attr.valueText || attr.valueNumber || '-'}</td>
                      <td className="px-6 py-4">
                        <div className="flex items-center gap-2">
                          <div className="w-16 h-1.5 bg-gray-200 rounded-full overflow-hidden">
                            <div className={`h-full rounded-full ${(attr.confidence || 0) >= 0.8 ? 'bg-green-500' : (attr.confidence || 0) >= 0.5 ? 'bg-yellow-500' : 'bg-red-500'}`} style={{ width: `${(attr.confidence || 0) * 100}%` }} />
                          </div>
                          <span className="text-xs font-bold text-gray-600">{Math.round((attr.confidence || 0) * 100)}%</span>
                        </div>
                      </td>
                      <td className="px-6 py-4">
                        <span className={`px-2 py-1 rounded-full text-xs font-medium ${
                          attr.validationStatus === 'PASSED' ? 'bg-green-100 text-green-700' :
                          attr.validationStatus === 'FAILED' ? 'bg-red-100 text-red-700' :
                          attr.validationStatus === 'WARNING' ? 'bg-yellow-100 text-yellow-700' :
                          'bg-gray-100 text-gray-600'
                        }`}>{attr.validationStatus?.replace(/_/g, ' ') || 'Unchecked'}</span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
