import { Plus } from "lucide-react";
import { FiltersBar } from "@/components/catalog/FiltersBar";
import { DataTable } from "@/components/catalog/DataTable";
import { Pagination } from "@/components/catalog/Pagination";
import { MOCK_PRODUCTS } from "@/lib/mock-data";

export default function CatalogPage() {
  return (
    <div className="space-y-6">
      <div className="flex justify-between items-center">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Catalog</h1>
          <p className="text-gray-500 mt-1">Browse and manage enriched product records</p>
        </div>
        <button className="px-4 py-2 bg-blue-600 text-white rounded-lg text-sm font-medium hover:bg-blue-700 transition-colors flex items-center gap-2">
          <Plus size={16} />
          Add Product
        </button>
      </div>

      <div className="bg-white rounded-xl shadow-sm border border-gray-200 flex flex-col">
        <FiltersBar />
        <DataTable data={MOCK_PRODUCTS} />
        <Pagination totalItems={248} itemsPerPage={5} currentPage={1} />
      </div>
    </div>
  );
}
