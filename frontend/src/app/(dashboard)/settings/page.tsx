"use client";

import { useState, useEffect } from "react";
import { User, Building, Save, RefreshCw, Shield, Bell } from "lucide-react";
import { useAuth } from "@/lib/auth-context";
import { api } from "@/lib/api";

export default function SettingsPage() {
  const { userId, orgId, projectId } = useAuth();
  const [org, setOrg] = useState<any>(null);
  const [project, setProject] = useState<any>(null);
  const [orgName, setOrgName] = useState('');
  const [orgDesc, setOrgDesc] = useState('');
  const [projectName, setProjectName] = useState('');
  const [projectDesc, setProjectDesc] = useState('');
  const [isLoading, setIsLoading] = useState(true);
  const [isSaving, setIsSaving] = useState(false);
  const [saveMessage, setSaveMessage] = useState('');

  useEffect(() => {
    const fetchData = async () => {
      setIsLoading(true);
      try {
        if (orgId) {
          const orgData = await api.getOrganization(orgId);
          setOrg(orgData);
          setOrgName(orgData.name || '');
          setOrgDesc(orgData.description || '');
        }
        if (projectId) {
          const projData = await api.getProject(projectId);
          setProject(projData);
          setProjectName(projData.name || '');
          setProjectDesc(projData.description || '');
        }
      } catch (err) {
        console.error(err);
      } finally {
        setIsLoading(false);
      }
    };
    fetchData();
  }, [orgId, projectId]);

  const saveOrg = async () => {
    if (!orgId) return;
    setIsSaving(true);
    setSaveMessage('');
    try {
      await api.updateOrganization(orgId, { name: orgName, description: orgDesc });
      setSaveMessage('Organization updated successfully');
      setTimeout(() => setSaveMessage(''), 3000);
    } catch (err: any) {
      setSaveMessage(err.message || 'Failed to update');
    } finally {
      setIsSaving(false);
    }
  };

  const saveProject = async () => {
    if (!projectId) return;
    setIsSaving(true);
    setSaveMessage('');
    try {
      await api.updateProject(projectId, { name: projectName, description: projectDesc });
      setSaveMessage('Project updated successfully');
      setTimeout(() => setSaveMessage(''), 3000);
    } catch (err: any) {
      setSaveMessage(err.message || 'Failed to update');
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <div className="space-y-6 max-w-3xl">
      <div>
        <h1 className="text-2xl font-bold text-gray-900">Settings</h1>
        <p className="text-gray-500 mt-1">Manage your organization and project settings</p>
      </div>

      {saveMessage && (
        <div className={`p-3 rounded-lg text-sm font-medium ${
          saveMessage.includes('success') ? 'bg-green-50 text-green-600 border border-green-100' : 'bg-red-50 text-red-600 border border-red-100'
        }`}>{saveMessage}</div>
      )}

      {isLoading ? (
        <div className="p-12 flex justify-center items-center">
          <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-indigo-600"></div>
        </div>
      ) : (
        <>
          {/* Organization Settings */}
          <div className="bg-white rounded-xl shadow-sm border border-gray-200 overflow-hidden">
            <div className="px-6 py-4 border-b border-gray-200 flex items-center gap-3">
              <div className="w-10 h-10 bg-indigo-50 rounded-lg flex items-center justify-center">
                <Building size={20} className="text-indigo-600" />
              </div>
              <div>
                <h3 className="text-lg font-bold text-gray-900">Organization</h3>
                <p className="text-sm text-gray-500">Manage your organization details</p>
              </div>
            </div>
            <div className="p-6 space-y-4">
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">Organization Name</label>
                <input
                  type="text"
                  value={orgName}
                  onChange={(e) => setOrgName(e.target.value)}
                  className="w-full border border-gray-300 rounded-lg p-2.5 text-sm focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500"
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">Description</label>
                <textarea
                  value={orgDesc}
                  onChange={(e) => setOrgDesc(e.target.value)}
                  className="w-full border border-gray-300 rounded-lg p-2.5 text-sm focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500"
                  rows={3}
                  placeholder="Organization description"
                />
              </div>
              <div className="flex justify-end">
                <button
                  onClick={saveOrg}
                  disabled={isSaving}
                  className="px-4 py-2.5 bg-indigo-600 text-white rounded-lg text-sm font-semibold hover:bg-indigo-700 transition-colors flex items-center gap-2 disabled:opacity-50"
                >
                  <Save size={16} />
                  {isSaving ? 'Saving...' : 'Save Changes'}
                </button>
              </div>
            </div>
          </div>

          {/* Project Settings */}
          <div className="bg-white rounded-xl shadow-sm border border-gray-200 overflow-hidden">
            <div className="px-6 py-4 border-b border-gray-200 flex items-center gap-3">
              <div className="w-10 h-10 bg-cyan-50 rounded-lg flex items-center justify-center">
                <Shield size={20} className="text-cyan-600" />
              </div>
              <div>
                <h3 className="text-lg font-bold text-gray-900">Project</h3>
                <p className="text-sm text-gray-500">Manage your project settings</p>
              </div>
            </div>
            <div className="p-6 space-y-4">
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">Project Name</label>
                <input
                  type="text"
                  value={projectName}
                  onChange={(e) => setProjectName(e.target.value)}
                  className="w-full border border-gray-300 rounded-lg p-2.5 text-sm focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500"
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">Description</label>
                <textarea
                  value={projectDesc}
                  onChange={(e) => setProjectDesc(e.target.value)}
                  className="w-full border border-gray-300 rounded-lg p-2.5 text-sm focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500"
                  rows={3}
                  placeholder="Project description"
                />
              </div>
              <div className="flex justify-end">
                <button
                  onClick={saveProject}
                  disabled={isSaving}
                  className="px-4 py-2.5 bg-indigo-600 text-white rounded-lg text-sm font-semibold hover:bg-indigo-700 transition-colors flex items-center gap-2 disabled:opacity-50"
                >
                  <Save size={16} />
                  {isSaving ? 'Saving...' : 'Save Changes'}
                </button>
              </div>
            </div>
          </div>

          {/* Account Info */}
          <div className="bg-white rounded-xl shadow-sm border border-gray-200 overflow-hidden">
            <div className="px-6 py-4 border-b border-gray-200 flex items-center gap-3">
              <div className="w-10 h-10 bg-purple-50 rounded-lg flex items-center justify-center">
                <User size={20} className="text-purple-600" />
              </div>
              <div>
                <h3 className="text-lg font-bold text-gray-900">Account</h3>
                <p className="text-sm text-gray-500">Your account information</p>
              </div>
            </div>
            <div className="p-6">
              <div className="grid grid-cols-2 gap-4">
                <div className="bg-gray-50 rounded-lg p-4">
                  <div className="text-xs font-semibold text-gray-500 uppercase tracking-wider mb-1">User ID</div>
                  <div className="text-sm font-mono text-gray-900 truncate">{userId}</div>
                </div>
                <div className="bg-gray-50 rounded-lg p-4">
                  <div className="text-xs font-semibold text-gray-500 uppercase tracking-wider mb-1">Organization ID</div>
                  <div className="text-sm font-mono text-gray-900 truncate">{orgId}</div>
                </div>
                <div className="bg-gray-50 rounded-lg p-4">
                  <div className="text-xs font-semibold text-gray-500 uppercase tracking-wider mb-1">Project ID</div>
                  <div className="text-sm font-mono text-gray-900 truncate">{projectId}</div>
                </div>
                <div className="bg-gray-50 rounded-lg p-4">
                  <div className="text-xs font-semibold text-gray-500 uppercase tracking-wider mb-1">Role</div>
                  <div className="text-sm text-gray-900">Organization Owner</div>
                </div>
              </div>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
