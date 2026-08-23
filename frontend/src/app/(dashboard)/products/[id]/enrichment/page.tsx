'use client';

import { useState, useEffect, useCallback } from 'react';
import { useParams } from 'next/navigation';
import { RefreshCw, PlayCircle, Clock, CheckCircle, AlertCircle, XCircle, Square } from "lucide-react";
import { api } from '@/lib/api';

export default function EnrichmentPage() {
  const { id } = useParams();
  const [jobs, setJobs] = useState<any[]>([]);
  const [activeJobs, setActiveJobs] = useState<any[]>([]);
  const [completedJobs, setCompletedJobs] = useState<any[]>([]);
  const [attributes, setAttributes] = useState<any[]>([]);
  const [conflicts, setConflicts] = useState<any[]>([]);
  const [isStartingJob, setIsStartingJob] = useState(false);
  const [isLoading, setIsLoading] = useState(true);
  const [activeTab, setActiveTab] = useState('active');

  const fetchData = async () => {
    if (!id) return;
    setIsLoading(true);
    try {
      let attrs: any[] = [];
      let confs: any[] = [];
      
      try { attrs = await api.getProductAttributes(id as string); } catch (e) {}
      try { confs = await api.getProductConflicts(id as string); } catch (e) {}
      
      setAttributes(attrs);
      setConflicts(confs);
    } catch (err) {
      console.error(err);
    } finally {
      setIsLoading(false);
    }
  };

  const startJob = async () => {
    if (!id) return;
    setIsStartingJob(true);
    try {
      const response = await api.createJob(id as string, { jobType: 'FULL_ENRICHMENT' });
      setActiveJobs(prev => [response, ...prev]);
      fetchData();
    } catch (err) {
      alert('Failed to start job. Please try again.');
    } finally {
      setIsStartingJob(false);
    }
  };

  const cancelJob = async (jobId: string) => {
    try {
      await api.cancelJob(jobId);
      setActiveJobs(prev => prev.filter(j => j.id !== jobId));
      fetchData();
    } catch (err) {
      alert('Failed to cancel job.');
    }
  };

  useEffect(() => {
    if (id) fetchData();
  }, [id]);

  const getStageLabel = (stage: string) => {
    const labels: Record<string, string> = {
      'SOURCE_DISCOVERY': 'Discovering Sources',
      'WEB_INTERACTION': 'Web Interaction',
      'EVIDENCE_ACQUISITION': 'Acquiring Evidence',
      'DOCUMENT_PARSING': 'Parsing Documents',
      'EXTRACTION': 'Extracting Data',
      'GAP_DETECTION': 'Detecting Gaps',
      'ENRICHMENT': 'Enriching Data',
      'VALIDATION': 'Validating',
      'CONFLICT_DETECTION': 'Detecting Conflicts',
      'RESOLUTION': 'Resolving',
    };
    return labels[stage] || stage?.replace(/_/g, ' ') || 'Processing';
  };

  const getStatusIcon = (status: string) => {
    switch (status) {
      case 'RUNNING': return <RefreshCw size={16} className="text-blue-500 animate-spin" />;
      case 'COMPLETED': return <CheckCircle size={16} className="text-green-500" />;
      case 'COMPLETED_WITH_CONFLICTS': return <AlertCircle size={16} className="text-yellow-500" />;
      case 'FAILED': return <XCircle size={16} className="text-red-500" />;
      case 'QUEUED': return <Clock size={16} className="text-gray-400" />;
      default: return <Square size={16} className="text-gray-400" />;
    }
  };

  const missingFields = attributes.filter(a => !a.valueText && !a.valueNumber);
  const lowConfidence = attributes.filter(a => a.confidence && a.confidence < 0.7);

  return (
    <div className="space-y-6">
      <div className="flex justify-between items-center">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Enrichment Queue</h1>
          <p className="text-gray-500 mt-1">AI-powered data enrichment and job monitoring</p>
        </div>
        <div className="flex gap-3">
          <button
            onClick={startJob}
            disabled={isStartingJob}
            className="px-4 py-2.5 bg-indigo-600 text-white rounded-lg text-sm font-semibold hover:bg-indigo-700 transition-colors flex items-center gap-2 shadow-sm disabled:opacity-50"
          >
            {isStartingJob ? (
              <RefreshCw size={16} className="animate-spin" />
            ) : (
              <PlayCircle size={16} />
            )}
            {isStartingJob ? 'Starting Job...' : 'Run Full Enrichment'}
          </button>
          <button
            onClick={fetchData}
            className="px-4 py-2.5 border border-gray-300 bg-white rounded-lg text-sm font-medium text-gray-700 hover:bg-gray-50 transition-colors flex items-center gap-2 shadow-sm"
          >
            <RefreshCw size={16} />
            Refresh
          </button>
        </div>
      </div>

      {/* Active Jobs */}
      {activeJobs.length > 0 && (
        <div className="space-y-3">
          <h3 className="text-sm font-semibold text-gray-700 uppercase tracking-wider">Active Jobs</h3>
          {activeJobs.map(job => (
            <div key={job.id} className="bg-blue-50 border border-blue-200 rounded-xl p-4">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-3">
                  <RefreshCw size={16} className="text-blue-500 animate-spin" />
                  <div>
                    <p className="font-semibold text-blue-900">{getStageLabel(job.currentStage || 'QUEUED')}</p>
                    <p className="text-sm text-blue-700">Job ID: <span className="font-mono">{job.id}</span></p>
                  </div>
                </div>
                <div className="flex items-center gap-3">
                  <div className="text-right">
                    <div className="text-sm font-medium text-blue-900">{job.progress || 0}%</div>
                    <div className="w-32 h-2 bg-blue-200 rounded-full overflow-hidden">
                      <div className="h-full bg-blue-600 rounded-full transition-all" style={{ width: `${job.progress || 0}%` }} />
                    </div>
                  </div>
                  <button
                    onClick={() => cancelJob(job.id)}
                    className="px-3 py-1.5 text-sm font-medium text-red-600 hover:bg-red-50 rounded-lg transition-colors"
                  >
                    Cancel
                  </button>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Summary Cards */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
        <div className="bg-white rounded-xl shadow-sm border border-gray-200 p-6">
          <div className="text-sm font-medium text-gray-500">Missing Fields</div>
          <div className="text-3xl font-bold text-orange-600 mt-2">{missingFields.length}</div>
          <div className="text-xs text-gray-400 mt-1">Need enrichment</div>
        </div>
        <div className="bg-white rounded-xl shadow-sm border border-gray-200 p-6">
          <div className="text-sm font-medium text-gray-500">Low Confidence</div>
          <div className="text-3xl font-bold text-yellow-600 mt-2">{lowConfidence.length}</div>
          <div className="text-xs text-gray-400 mt-1">Below 70% confidence</div>
        </div>
        <div className="bg-white rounded-xl shadow-sm border border-gray-200 p-6">
          <div className="text-sm font-medium text-gray-500">Conflicts</div>
          <div className="text-3xl font-bold text-red-600 mt-2">{conflicts.length}</div>
          <div className="text-xs text-gray-400 mt-1">Need resolution</div>
        </div>
      </div>

      {/* Tabs */}
      <div className="flex gap-2">
        {[
          { id: 'active', label: 'Missing Fields', count: missingFields.length },
          { id: 'low', label: 'Low Confidence', count: lowConfidence.length },
          { id: 'conflicts', label: 'Conflicts', count: conflicts.length },
        ].map(tab => (
          <button
            key={tab.id}
            onClick={() => setActiveTab(tab.id)}
            className={`px-4 py-2 rounded-full text-sm font-medium transition-colors flex items-center gap-2 border ${
              activeTab === tab.id
                ? "bg-indigo-600 text-white border-indigo-600"
                : "bg-white text-gray-600 border-gray-300 hover:border-indigo-400 hover:text-indigo-600"
            }`}
          >
            {tab.label}
            <span className={`text-xs px-1.5 py-0.5 rounded-full font-bold ${
              activeTab === tab.id ? "bg-white/25 text-white" : "bg-gray-100 text-gray-600"
            }`}>{tab.count}</span>
          </button>
        ))}
      </div>

      {/* Data Table */}
      <div className="w-full overflow-x-auto bg-white rounded-xl shadow-sm border border-gray-200">
        {isLoading ? (
          <div className="p-12 flex justify-center items-center">
            <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-indigo-600"></div>
          </div>
        ) : (
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="border-b border-gray-200 bg-gray-50 text-xs font-semibold text-gray-500 uppercase tracking-wider">
                <th className="px-6 py-3">Attribute</th>
                <th className="px-6 py-3">Current Value</th>
                <th className="px-6 py-3">Confidence</th>
                <th className="px-6 py-3">Status</th>
                {activeTab === 'conflicts' && <th className="px-6 py-3">Conflict Type</th>}
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100 bg-white">
              {activeTab === 'active' && missingFields.map((attr) => (
                <tr key={attr.id} className="hover:bg-gray-50/50 transition-colors">
                  <td className="px-6 py-4 text-sm font-medium text-gray-900">{attr.attributeName}</td>
                  <td className="px-6 py-4 text-sm text-gray-500">-</td>
                  <td className="px-6 py-4 text-sm text-gray-500">-</td>
                  <td className="px-6 py-4"><span className="px-2 py-1 rounded text-xs font-medium bg-orange-100 text-orange-700">Missing</span></td>
                </tr>
              ))}
              {activeTab === 'low' && lowConfidence.map((attr) => (
                <tr key={attr.id} className="hover:bg-gray-50/50 transition-colors">
                  <td className="px-6 py-4 text-sm font-medium text-gray-900">{attr.attributeName}</td>
                  <td className="px-6 py-4 text-sm text-gray-600">{attr.valueText || attr.valueNumber || '-'}</td>
                  <td className="px-6 py-4">
                    <div className="flex items-center gap-2">
                      <div className="w-20 h-1.5 bg-gray-200 rounded-full overflow-hidden">
                        <div className="h-full bg-yellow-400 rounded-full" style={{ width: `${(attr.confidence || 0) * 100}%` }} />
                      </div>
                      <span className="text-xs font-bold text-yellow-600">{Math.round((attr.confidence || 0) * 100)}%</span>
                    </div>
                  </td>
                  <td className="px-6 py-4"><span className="px-2 py-1 rounded text-xs font-medium bg-yellow-100 text-yellow-700">Low</span></td>
                </tr>
              ))}
              {activeTab === 'conflicts' && conflicts.map((conflict) => (
                <tr key={conflict.id} className="hover:bg-gray-50/50 transition-colors">
                  <td className="px-6 py-4 text-sm font-medium text-gray-900">{conflict.attributeName}</td>
                  <td className="px-6 py-4 text-sm text-gray-600">{conflict.description || 'Multiple values found'}</td>
                  <td className="px-6 py-4">-</td>
                  <td className="px-6 py-4"><span className="px-2 py-1 rounded text-xs font-medium bg-red-100 text-red-700">{conflict.status}</span></td>
                  <td className="px-6 py-4 text-sm text-gray-500">{conflict.conflictType?.replace(/_/g, ' ')}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        
        {!isLoading && (
          <div className="px-6 py-3 border-t border-gray-100 text-sm text-gray-500">
            Showing {activeTab === 'active' ? missingFields.length : activeTab === 'low' ? lowConfidence.length : conflicts.length} items
          </div>
        )}
      </div>
    </div>
  );
}
