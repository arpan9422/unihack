"use client";

import { useState, useEffect } from "react";
import { useParams } from "next/navigation";
import { FileText, Download, RefreshCw, Plus, Clock, CheckCircle, XCircle } from "lucide-react";
import { api } from "@/lib/api";

export default function ReportsPage() {
  const { id } = useParams();
  const [reports, setReports] = useState<any[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [isGenerating, setIsGenerating] = useState(false);
  const [selectedType, setSelectedType] = useState('COMPLIANCE');
  const [selectedFormat, setSelectedFormat] = useState('PDF');

  const fetchReports = async () => {
    if (!id) return;
    setIsLoading(true);
    try {
      const data = await api.getProductReports(id as string);
      setReports(data);
    } catch (err) {
      console.error(err);
    } finally {
      setIsLoading(false);
    }
  };

  const generateReport = async () => {
    if (!id) return;
    setIsGenerating(true);
    try {
      await api.requestReport(id as string, {
        reportType: selectedType,
        reportFormat: selectedFormat,
      });
      fetchReports();
    } catch (err) {
      alert('Failed to generate report');
    } finally {
      setIsGenerating(false);
    }
  };

  useEffect(() => {
    if (id) fetchReports();
  }, [id]);

  const reportTypes = [
    { value: 'COMPLIANCE', label: 'Compliance Report', desc: 'Regulatory compliance analysis' },
    { value: 'GAP_ANALYSIS', label: 'Gap Analysis', desc: 'Missing data identification' },
    { value: 'EXPORT_SUMMARY', label: 'Export Summary', desc: 'Data export overview' },
    { value: 'AUDIT_TRAIL', label: 'Audit Trail', desc: 'Change history tracking' },
    { value: 'QUALITY_SCORE', label: 'Quality Score', desc: 'Data quality assessment' },
  ];

  const getStatusIcon = (status: string) => {
    switch (status) {
      case 'COMPLETED': return <CheckCircle size={16} className="text-green-500" />;
      case 'GENERATING': return <RefreshCw size={16} className="text-blue-500 animate-spin" />;
      case 'FAILED': return <XCircle size={16} className="text-red-500" />;
      default: return <Clock size={16} className="text-yellow-500" />;
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex justify-between items-center">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Reports</h1>
          <p className="text-gray-500 mt-1">Generate and download product intelligence reports</p>
        </div>
        <button
          onClick={fetchReports}
          className="flex items-center gap-2 px-4 py-2.5 border border-gray-300 bg-white rounded-lg text-sm font-medium text-gray-700 hover:bg-gray-50 transition-colors"
        >
          <RefreshCw size={16} className={isLoading ? "animate-spin" : ""} />
          Refresh
        </button>
      </div>

      {/* Generate Report */}
      <div className="bg-white rounded-xl shadow-sm border border-gray-200 p-6">
        <h3 className="text-lg font-bold text-gray-900 mb-4">Generate New Report</h3>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-2">Report Type</label>
            <select
              value={selectedType}
              onChange={(e) => setSelectedType(e.target.value)}
              className="w-full border border-gray-300 rounded-lg p-2.5 text-sm focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500"
            >
              {reportTypes.map(type => (
                <option key={type.value} value={type.value}>{type.label}</option>
              ))}
            </select>
            <p className="text-xs text-gray-500 mt-1">{reportTypes.find(t => t.value === selectedType)?.desc}</p>
          </div>
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-2">Format</label>
            <select
              value={selectedFormat}
              onChange={(e) => setSelectedFormat(e.target.value)}
              className="w-full border border-gray-300 rounded-lg p-2.5 text-sm focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500"
            >
              <option value="PDF">PDF</option>
              <option value="JSON">JSON</option>
              <option value="CSV">CSV</option>
              <option value="HTML">HTML</option>
            </select>
          </div>
          <div className="flex items-end">
            <button
              onClick={generateReport}
              disabled={isGenerating}
              className="w-full px-4 py-2.5 bg-indigo-600 text-white rounded-lg text-sm font-semibold hover:bg-indigo-700 transition-colors flex items-center justify-center gap-2 disabled:opacity-50"
            >
              {isGenerating ? <RefreshCw size={16} className="animate-spin" /> : <Plus size={16} />}
              {isGenerating ? 'Generating...' : 'Generate Report'}
            </button>
          </div>
        </div>
      </div>

      {/* Reports List */}
      <div className="bg-white rounded-xl shadow-sm border border-gray-200 overflow-hidden">
        <div className="px-6 py-4 border-b border-gray-200">
          <h3 className="text-lg font-bold text-gray-900">Generated Reports</h3>
        </div>
        {isLoading ? (
          <div className="p-12 flex justify-center items-center">
            <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-indigo-600"></div>
          </div>
        ) : reports.length === 0 ? (
          <div className="p-16 flex flex-col items-center justify-center text-gray-500">
            <div className="w-16 h-16 bg-gray-100 rounded-2xl flex items-center justify-center mb-4">
              <FileText size={24} className="text-gray-400" />
            </div>
            <p className="text-lg font-medium text-gray-900 mb-1">No reports yet</p>
            <p className="text-sm text-gray-500">Generate your first report above</p>
          </div>
        ) : (
          <div className="divide-y divide-gray-100">
            {reports.map((report) => (
              <div key={report.id} className="px-6 py-4 flex items-center justify-between hover:bg-gray-50 transition-colors">
                <div className="flex items-center gap-4">
                  {getStatusIcon(report.status)}
                  <div>
                    <p className="text-sm font-medium text-gray-900">{report.reportType?.replace(/_/g, ' ')}</p>
                    <p className="text-xs text-gray-500">{report.reportFormat} &middot; {new Date(report.createdAt).toLocaleDateString()}</p>
                  </div>
                </div>
                <div className="flex items-center gap-3">
                  <span className={`px-2 py-1 rounded-full text-xs font-medium ${
                    report.status === 'COMPLETED' ? 'bg-green-100 text-green-700' :
                    report.status === 'GENERATING' ? 'bg-blue-100 text-blue-700' :
                    report.status === 'FAILED' ? 'bg-red-100 text-red-700' :
                    'bg-yellow-100 text-yellow-700'
                  }`}>{report.status}</span>
                  {report.status === 'COMPLETED' && (
                    <button className="p-2 text-gray-400 hover:text-indigo-600 hover:bg-indigo-50 rounded-lg transition-colors">
                      <Download size={16} />
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
