export type ValidationStatus = "Verified" | "Partially Verified" | "Needs Review" | "Unverified";

export interface Product {
  id: string;
  title: string;
  brand: string;
  category: string;
  confidence: number;
  validationStatus: ValidationStatus;
  lastUpdated: string;
  imageUrl?: string;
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
