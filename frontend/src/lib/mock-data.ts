import { 
  Product, 
  ProductDetails, 
  EnrichmentTask, 
  ValidationError,
  GraphNode, 
  GraphEdge,
  SourceDocument,
  ExtractionHighlight
} from "@/types";
export const MOCK_PRODUCTS: Product[] = [
  {
    id: "PRD-78291",
    title: "Stainless Steel Ball Valve",
    brand: "FlowMate",
    category: "Valves > Ball Valves",
    confidence: 87,
    validationStatus: "Verified",
    lastUpdated: "May 20, 2025 10:30 AM",
    imageUrl: "https://images.unsplash.com/photo-1621252179022-75d1f8803cc7?w=100&h=100&fit=crop"
  },
  {
    id: "PRD-78290",
    title: "Gate Valve – Cast Iron",
    brand: "FlowMate",
    category: "Valves > Gate Valves",
    confidence: 76,
    validationStatus: "Partially Verified",
    lastUpdated: "May 20, 2025 09:15 AM",
    imageUrl: "https://images.unsplash.com/photo-1581092160562-40aa08e78837?w=100&h=100&fit=crop"
  },
  {
    id: "PRD-78289",
    title: "PVC Pipe – Schedule 40",
    brand: "AquaFlow",
    category: "Pipes > PVC Pipes",
    confidence: 92,
    validationStatus: "Verified",
    lastUpdated: "May 19, 2025 04:45 PM",
    imageUrl: "https://images.unsplash.com/photo-1558618666-fcd25c85cd64?w=100&h=100&fit=crop"
  },
  {
    id: "PRD-78288",
    title: "DIN 933 Hex Bolt",
    brand: "BoltCraft",
    category: "Fasteners > Bolts",
    confidence: 68,
    validationStatus: "Needs Review",
    lastUpdated: "May 19, 2025 02:10 PM",
    imageUrl: undefined
  },
  {
    id: "PRD-78287",
    title: "SS 304 Flange",
    brand: "SteelPro",
    category: "Flanges > SS Flanges",
    confidence: 81,
    validationStatus: "Verified",
    lastUpdated: "May 19, 2025 11:30 AM",
    imageUrl: "https://images.unsplash.com/photo-1581091226825-a6a2a5aee158?w=100&h=100&fit=crop"
  }
];



export const MOCK_PRODUCT_DETAILS: ProductDetails = {
  ...MOCK_PRODUCTS[0],
  description: "High-performance stainless steel ball valve designed for industrial flow control applications. Features a full port design for minimal pressure drop and PTFE seats for reliable sealing.",
  images: [
    "https://images.unsplash.com/photo-1621252179022-75d1f8803cc7?w=800&h=600&fit=crop",
    "https://images.unsplash.com/photo-1581092160562-40aa08e78837?w=800&h=600&fit=crop",
    "https://images.unsplash.com/photo-1581092334651-ddf26d9a09d0?w=800&h=600&fit=crop"
  ],
  fields: [
    { id: "f1", group: "Specifications", name: "Material", value: "316 Stainless Steel", confidence: 98, source: "Spec Sheet v2.pdf", validationStatus: "Verified" },
    { id: "f2", group: "Specifications", name: "Pressure Rating", value: "1000 WOG", confidence: 95, source: "Spec Sheet v2.pdf", validationStatus: "Verified" },
    { id: "f3", group: "Specifications", name: "Connection Type", value: "NPT Threaded", confidence: 88, source: "Vendor Website", validationStatus: "Partially Verified" },
    { id: "f4", group: "About", name: "Operating Temp", value: "-20°F to 400°F", confidence: 45, source: "Extracted from Image", validationStatus: "Needs Review" },
    { id: "f5", group: "Compliance", name: "Lead Free", value: "Yes (NSF 61)", confidence: 92, source: "Compliance DB", validationStatus: "Verified" },
    { id: "f6", group: "Commercial", name: "Warranty", value: "5 Years", confidence: 15, source: "Unknown", validationStatus: "Unverified" },
  ]
};



export const MOCK_ENRICHMENT_TASKS: EnrichmentTask[] = [
  {
    id: "TASK-1",
    productId: "PRD-78290",
    productTitle: "Flowmate Ball Valve",
    fieldName: "Max Temperature",
    currentValue: "200°F",
    suggestedValue: "400°F",
    confidence: 96,
    source: "Spec Sheet v2.pdf",
    status: "Pending"
  },
  {
    id: "TASK-2",
    productId: "PRD-78292",
    productTitle: "Heavy Duty Actuator Series A",
    fieldName: "Voltage",
    currentValue: "-",
    suggestedValue: "24V DC",
    confidence: 88,
    source: "Vendor Website",
    status: "Pending"
  },
  {
    id: "TASK-3",
    productId: "PRD-78294",
    productTitle: "Centrifugal Pump X-1000",
    fieldName: "Flow Rate",
    currentValue: "50 GPM",
    suggestedValue: "100 GPM",
    confidence: 42,
    source: "Image Extraction",
    status: "Needs Review"
  }
];



export const MOCK_VALIDATION_ERRORS: ValidationError[] = [
  {
    id: "ERR-001",
    productId: "PRD-78292",
    productTitle: "Heavy Duty Actuator Series A",
    issue: "Conflicting Voltage specification between Spec Sheet (24V DC) and Website (120V AC).",
    severity: "High",
    timestamp: "10 minutes ago"
  },
  {
    id: "ERR-002",
    productId: "PRD-78294",
    productTitle: "Centrifugal Pump X-1000",
    issue: "Extracted Flow Rate (50 GPM) is outside the expected historical bounds for this category.",
    severity: "Medium",
    timestamp: "45 minutes ago"
  },
  {
    id: "ERR-003",
    productId: "PRD-78280",
    productTitle: "Brass Gate Valve 1-inch",
    issue: "Missing NSF 61 compliance certificate.",
    severity: "Low",
    timestamp: "2 hours ago"
  }
];



export const MOCK_GRAPH_NODES: GraphNode[] = [
  { id: "node-1", label: "Flowmate Ball Valve", type: "Product", x: 400, y: 300 },
  
  { id: "node-2", label: "Material: 316 Stainless", type: "Attribute", confidence: 98, x: 200, y: 150 },
  { id: "node-3", label: "Pressure: 1000 WOG", type: "Attribute", confidence: 95, x: 600, y: 150 },
  { id: "node-4", label: "Temp: 400°F", type: "Attribute", confidence: 45, x: 200, y: 450 },
  { id: "node-5", label: "Connection: NPT", type: "Attribute", confidence: 88, x: 600, y: 450 },

  { id: "node-6", label: "Spec Sheet v2.pdf", type: "Source", x: 400, y: 50 },
  { id: "node-7", label: "Vendor Website", type: "Source", x: 800, y: 300 },
  { id: "node-8", label: "Extracted Image", type: "Source", x: 400, y: 550 },
];

export const MOCK_GRAPH_EDGES: GraphEdge[] = [
  { id: "edge-1", sourceId: "node-1", targetId: "node-2" },
  { id: "edge-2", sourceId: "node-1", targetId: "node-3" },
  { id: "edge-3", sourceId: "node-1", targetId: "node-4" },
  { id: "edge-4", sourceId: "node-1", targetId: "node-5" },
  
  { id: "edge-5", sourceId: "node-2", targetId: "node-6" },
  { id: "edge-6", sourceId: "node-3", targetId: "node-6" },
  { id: "edge-7", sourceId: "node-5", targetId: "node-7" },
  { id: "edge-8", sourceId: "node-4", targetId: "node-8" },
];



export const MOCK_DOCUMENTS: SourceDocument[] = [
  { id: "doc-1", filename: "Spec Sheet v2.pdf", type: "PDF", uploadDate: "Aug 15, 2026", pageCount: 4, thumbnailUrl: "https://images.unsplash.com/photo-1616628188506-4b8a2e2c0e70?w=100&h=140&fit=crop" },
  { id: "doc-2", filename: "Vendor Website Capture", type: "Web", uploadDate: "Aug 18, 2026", pageCount: 1, thumbnailUrl: "https://images.unsplash.com/photo-1498050108023-c5249f4df085?w=100&h=140&fit=crop" },
  { id: "doc-3", filename: "Engineering Drawing", type: "Image", uploadDate: "Aug 20, 2026", pageCount: 1, thumbnailUrl: "https://images.unsplash.com/photo-1581091226825-a6a2a5aee158?w=100&h=140&fit=crop" },
];

export const MOCK_HIGHLIGHTS: ExtractionHighlight[] = [
  { id: "h-1", documentId: "doc-1", pageNumber: 1, fieldName: "Material", extractedValue: "316 Stainless Steel", confidence: 98, box: { x: 25, y: 35, width: 30, height: 5 } },
  { id: "h-2", documentId: "doc-1", pageNumber: 1, fieldName: "Pressure Rating", extractedValue: "1000 WOG", confidence: 95, box: { x: 25, y: 45, width: 25, height: 5 } },
  { id: "h-3", documentId: "doc-1", pageNumber: 1, fieldName: "Max Temp", extractedValue: "400°F", confidence: 85, box: { x: 55, y: 45, width: 20, height: 5 } },
];
