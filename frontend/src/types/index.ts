export type ValidationStatus = "Verified" | "Partially Verified" | "Needs Review" | "Unverified";

export interface Product {
  id: string;
  projectId: string;
  productName: string;
  brand?: string;
  manufacturer?: string;
  modelNumber?: string;
  category?: string;
  description?: string;
  skuOrId?: string;
  status: string;
  currentJobId?: string;
  overallConfidence?: number;
  createdAt: string;
  updatedAt: string;
}

export interface ProductField {
  id: string;
  group: "About" | "Specifications" | "Compliance" | "Commercial";
  name: string;
  value: string;
  confidence: number;
  source: string;
  validationStatus: ValidationStatus;
}

export interface ProductDetails extends Product {
  description: string;
  images: string[];
  fields: ProductField[];
}

export interface EnrichmentTask {
  id: string;
  productId: string;
  productTitle: string;
  fieldName: string;
  currentValue: string;
  suggestedValue: string;
  confidence: number;
  source: string;
  status: "Pending" | "In Progress" | "Needs Review";
}

export interface ValidationError {
  id: string;
  productId: string;
  productTitle: string;
  issue: string;
  severity: "High" | "Medium" | "Low";
  timestamp: string;
}

export interface GraphNode {
  id: string;
  label: string;
  type: "Product" | "Attribute" | "Source";
  confidence?: number;
  x: number;
  y: number;
}

export interface GraphEdge {
  id: string;
  sourceId: string;
  targetId: string;
}

export interface SourceDocument {
  id: string;
  filename: string;
  type: "PDF" | "Image" | "Web";
  uploadDate: string;
  pageCount: number;
  thumbnailUrl: string;
}

export interface ExtractionHighlight {
  id: string;
  documentId: string;
  pageNumber: number;
  fieldName: string;
  extractedValue: string;
  confidence: number;
  box: { x: number; y: number; width: number; height: number };
}

// Backend-aligned types
export interface Attribute {
  id: string;
  productId: string;
  attributeName: string;
  normalizedName: string;
  valueText?: string;
  valueNumber?: number;
  valueUnit?: string;
  valueJson?: string;
  status: string;
  confidence?: number;
  validationStatus: string;
  createdAt: string;
}

export interface Source {
  id: string;
  productId: string;
  sourceUrl: string;
  sourceType: string;
  title?: string;
  domainName?: string;
  reliabilityScore?: number;
  createdAt: string;
}

export interface Conflict {
  id: string;
  productId: string;
  attributeId?: string;
  attributeName: string;
  conflictType: string;
  status: string;
  resolvedValue?: string;
  resolutionMethod?: string;
  resolutionReason?: string;
  candidates?: ConflictCandidate[];
  createdAt: string;
}

export interface ConflictCandidate {
  id: string;
  conflictId: string;
  valueText?: string;
  valueNumber?: number;
  sourceId?: string;
  sourceUrl?: string;
  confidence?: number;
  snippet?: string;
  isSelected: boolean;
}

export interface Evidence {
  id: string;
  attributeId: string;
  sourceId?: string;
  documentId?: string;
  sourceUrl?: string;
  snippet?: string;
  pageNumber?: number;
  extractionMethod: string;
  confidence?: number;
  createdAt: string;
}

export interface Job {
  id: string;
  productId: string;
  projectId: string;
  jobType: string;
  status: string;
  currentStage?: string;
  progress: number;
  startedAt?: string;
  completedAt?: string;
  errorMessage?: string;
  createdAt: string;
}

export interface JobEvent {
  id: number;
  jobId: string;
  eventType: string;
  stage?: string;
  progress?: number;
  message?: string;
  createdAt: string;
}

export interface Report {
  id: string;
  productId: string;
  projectId: string;
  jobId?: string;
  reportType: string;
  reportFormat: string;
  status: string;
  storagePath?: string;
  fileSize?: number;
  createdAt: string;
  updatedAt: string;
}

export interface Document {
  id: string;
  productId: string;
  sourceId?: string;
  fileName: string;
  documentType: string;
  status: string;
  fileSize?: number;
  mimeType?: string;
  url?: string;
  createdAt: string;
}
