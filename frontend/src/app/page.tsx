import { MOCK_PRODUCT_DETAILS } from "@/lib/mock-data";
import { SummaryCard } from "@/components/overview/SummaryCard";
import { ImageGallery } from "@/components/overview/ImageGallery";
import { KeyInfo } from "@/components/overview/KeyInfo";
import { FieldsTable } from "@/components/overview/FieldsTable";

export default function OverviewPage() {
  const product = MOCK_PRODUCT_DETAILS;

  return (
    <div className="space-y-6 max-w-[1400px] mx-auto">
      {/* Page Header */}
      <div className="flex justify-between items-center">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Overview</h1>
          <p className="text-gray-500 mt-1">Product details and confidence analysis</p>
        </div>
        <div className="flex gap-3">
          <button className="px-4 py-2 border border-gray-300 rounded-lg text-sm font-medium text-gray-700 hover:bg-gray-50 transition-colors">
            Edit Profile
          </button>
          <button className="px-4 py-2 bg-blue-600 text-white rounded-lg text-sm font-medium hover:bg-blue-700 transition-colors">
            Export JSON
          </button>
        </div>
      </div>

      {/* Top Section: Summary Card */}
      <SummaryCard product={product} />

      {/* Middle Section: Images & Key Info Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div className="lg:col-span-4">
          <div className="bg-white rounded-xl shadow-sm border border-gray-200 p-6 h-full">
             <ImageGallery images={product.images} />
          </div>
        </div>
        <div className="lg:col-span-8">
          <div className="bg-white rounded-xl shadow-sm border border-gray-200 p-6 h-full">
            <KeyInfo product={product} />
          </div>
        </div>
      </div>

      {/* Bottom Section: Fields Table */}
      <div>
        <h3 className="text-lg font-bold text-gray-900 mb-4">Extracted Fields</h3>
        <FieldsTable fields={product.fields} />
      </div>
    </div>
  );
}
