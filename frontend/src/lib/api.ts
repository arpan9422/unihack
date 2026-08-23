const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8080/api';

export const getUserId = (): string | null => {
  if (typeof window === 'undefined') return null;
  return localStorage.getItem('prism_user_id');
};

export const setUserId = (id: string) => {
  if (typeof window !== 'undefined') {
    localStorage.setItem('prism_user_id', id);
  }
};

export const clearUserId = () => {
  if (typeof window !== 'undefined') {
    localStorage.removeItem('prism_user_id');
  }
};

export async function apiFetch<T>(endpoint: string, options: RequestInit = {}): Promise<T> {
  const userId = getUserId();
  const headers = new Headers(options.headers || {});
  
  if (userId) {
    headers.set('X-User-Id', userId);
  }
  
  if (!headers.has('Content-Type') && !(options.body instanceof FormData)) {
    headers.set('Content-Type', 'application/json');
  }

  const response = await fetch(`${API_BASE_URL}${endpoint}`, {
    ...options,
    headers,
  });

  if (!response.ok) {
    let errorMsg = 'An error occurred';
    try {
      const errorData = await response.json();
      errorMsg = errorData.message || errorData.error || errorMsg;
    } catch (e) {
      errorMsg = response.statusText;
    }
    throw new Error(errorMsg);
  }

  if (response.status === 204 || response.headers.get('content-length') === '0') {
    return {} as T;
  }
  
  try {
    const data = await response.json();
    return data.data !== undefined ? data.data : data;
  } catch (e) {
    return {} as T;
  }
}

export const api = {
  // Users
  createUser: (data: { email: string; firstName: string; lastName: string }) =>
    apiFetch<any>('/users', { method: 'POST', body: JSON.stringify(data) }),

  // Organizations
  createOrganization: (data: { name: string; slug: string; description?: string }) =>
    apiFetch<any>('/organizations', { method: 'POST', body: JSON.stringify(data) }),
  getMyOrganizations: () => apiFetch<any[]>('/organizations/my', { method: 'GET' }),
  getOrganization: (orgId: string) =>
    apiFetch<any>(`/organizations/${orgId}`, { method: 'GET' }),
  updateOrganization: (orgId: string, data: { name?: string; description?: string }) =>
    apiFetch<any>(`/organizations/${orgId}`, { method: 'PATCH', body: JSON.stringify(data) }),

  // Projects
  createProject: (orgId: string, data: { name: string; slug: string; description?: string }) =>
    apiFetch<any>(`/organizations/${orgId}/projects`, { method: 'POST', body: JSON.stringify(data) }),
  getOrganizationProjects: (orgId: string) =>
    apiFetch<any[]>(`/organizations/${orgId}/projects`, { method: 'GET' }),
  getProject: (projectId: string) =>
    apiFetch<any>(`/projects/${projectId}`, { method: 'GET' }),
  updateProject: (projectId: string, data: { name?: string; description?: string; status?: string }) =>
    apiFetch<any>(`/projects/${projectId}`, { method: 'PATCH', body: JSON.stringify(data) }),

  // Products
  createProduct: (projectId: string, data: {
    productName: string;
    brand?: string;
    manufacturer?: string;
    modelNumber?: string;
    category?: string;
    description?: string;
    skuOrId?: string;
  }) => apiFetch<any>(`/projects/${projectId}/products`, { method: 'POST', body: JSON.stringify(data) }),
  getProjectProducts: (projectId: string) =>
    apiFetch<any>(`/projects/${projectId}/products`, { method: 'GET' }),
  getProduct: (productId: string) =>
    apiFetch<any>(`/products/${productId}`, { method: 'GET' }),
  updateProduct: (productId: string, data: any) =>
    apiFetch<any>(`/products/${productId}`, { method: 'PATCH', body: JSON.stringify(data) }),
  deleteProduct: (productId: string) =>
    apiFetch<any>(`/products/${productId}`, { method: 'DELETE' }),

  // Intelligence & Export
  getProductIntelligence: (productId: string) =>
    apiFetch<any>(`/products/${productId}/intelligence`, { method: 'GET' }),
  exportProductJson: (productId: string) =>
    apiFetch<any>(`/products/${productId}/export/json`, { method: 'GET' }),
  exportProductCsv: (productId: string) =>
    apiFetch<any>(`/products/${productId}/export/csv`, { method: 'GET' }),

  // Jobs
  createJob: (productId: string, data: { jobType?: string } = { jobType: 'FULL_ENRICHMENT' }) =>
    apiFetch<any>(`/products/${productId}/jobs`, { method: 'POST', body: JSON.stringify(data) }),
  getJob: (jobId: string) =>
    apiFetch<any>(`/jobs/${jobId}`, { method: 'GET' }),
  getJobEvents: (jobId: string) =>
    apiFetch<any[]>(`/jobs/${jobId}/events`, { method: 'GET' }),
  retryJob: (jobId: string) =>
    apiFetch<any>(`/jobs/${jobId}/retry`, { method: 'POST' }),
  getJobPim: (jobId: string) =>
    apiFetch<any>(`/jobs/${jobId}/pim`, { method: 'GET' }),
  cancelJob: (jobId: string) =>
    apiFetch<any>(`/jobs/${jobId}/cancel`, { method: 'POST' }),

  // Attributes
  getProductAttributes: (productId: string) =>
    apiFetch<any[]>(`/products/${productId}/attributes`, { method: 'GET' }),
  updateAttribute: (attributeId: string, data: { valueText?: string; valueNumber?: number; valueUnit?: string; status?: string }) =>
    apiFetch<any>(`/attributes/${attributeId}`, { method: 'PATCH', body: JSON.stringify(data) }),

  // Sources
  getProductSources: (productId: string) =>
    apiFetch<any[]>(`/products/${productId}/sources`, { method: 'GET' }),

  // Documents
  getProductDocuments: (productId: string) =>
    apiFetch<any[]>(`/products/${productId}/documents`, { method: 'GET' }),

  // Evidence
  getAttributeEvidence: (attributeId: string) =>
    apiFetch<any[]>(`/attributes/${attributeId}/evidence`, { method: 'GET' }),

  // Conflicts
  getProductConflicts: (productId: string) =>
    apiFetch<any[]>(`/products/${productId}/conflicts`, { method: 'GET' }),
  getConflict: (conflictId: string) =>
    apiFetch<any>(`/conflicts/${conflictId}`, { method: 'GET' }),
  resolveConflict: (conflictId: string, data: { resolvedValue: string; resolutionMethod?: string; resolutionReason?: string }) =>
    apiFetch<any>(`/conflicts/${conflictId}/resolve`, { method: 'POST', body: JSON.stringify(data) }),
  dismissConflict: (conflictId: string) =>
    apiFetch<any>(`/conflicts/${conflictId}/dismiss`, { method: 'POST' }),

  // Reports
  requestReport: (productId: string, data: { reportType?: string; reportFormat?: string }) =>
    apiFetch<any>(`/products/${productId}/reports`, { method: 'POST', body: JSON.stringify(data) }),
  getProductReports: (productId: string) =>
    apiFetch<any[]>(`/products/${productId}/reports`, { method: 'GET' }),
  getReport: (reportId: string) =>
    apiFetch<any>(`/reports/${reportId}`, { method: 'GET' }),

  // Ingestion
  importProductsCsv: (projectId: string, file: File) => {
    const formData = new FormData();
    formData.append('file', file);
    return apiFetch<any>(`/projects/${projectId}/products/import`, {
      method: 'POST',
      body: formData,
      headers: {},
    });
  },
};
