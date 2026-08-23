'use client';

import { useEffect, useState } from "react";
import { Plus, RefreshCcw, Search, X, Upload, FileSpreadsheet, Info } from "lucide-react";
import { DataTable } from "@/components/catalog/DataTable";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";

export default function CatalogPage() {
  const { projectId } = useAuth();
  const [products, setProducts] = useState<any[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState('');
  const [searchQuery, setSearchQuery] = useState('');

  const fetchProducts = async () => {
    if (!projectId) return;
    setIsLoading(true);
    setError('');
    try {
      const response = await api.getProjectProducts(projectId);
      setProducts(response.content || response || []);
    } catch (err: any) {
      setError(err.message || 'Failed to fetch products');
    } finally {
      setIsLoading(false);
    }
  };

  // Add Product Modal state
  const [isAdding, setIsAdding] = useState(false);
  const [newProduct, setNewProduct] = useState({
    productName: '',
    brand: '',
    manufacturer: '',
    modelNumber: '',
    skuOrId: '',
  });
  const [isSubmitting, setIsSubmitting] = useState(false);

  // CSV Import state
  const [isImporting, setIsImporting] = useState(false);
  const [importFile, setImportFile] = useState<File | null>(null);
  const [importResult, setImportResult] = useState<any>(null);

  const handleAddProduct = async () => {
    if (!newProduct.productName.trim() || !projectId) return;
    setIsSubmitting(true);
    try {
      await api.createProduct(projectId, newProduct);
      setNewProduct({ productName: '', brand: '', manufacturer: '', modelNumber: '', skuOrId: '' });
      setIsAdding(false);
      fetchProducts();
    } catch (err: any) {
      alert(err.message || 'Failed to create product');
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleCsvImport = async () => {
    if (!importFile || !projectId) return;
    setIsSubmitting(true);
    try {
      const result = await api.importProductsCsv(projectId, importFile);
      setImportResult(result);
      setImportFile(null);
      fetchProducts();
    } catch (err: any) {
      alert(err.message || 'Failed to import CSV');
    } finally {
      setIsSubmitting(false);
    }
  };

  const filteredProducts = products.filter(p => {
    if (!searchQuery) return true;
    const q = searchQuery.toLowerCase();
    return (
      (p.productName || '').toLowerCase().includes(q) ||
      (p.brand || '').toLowerCase().includes(q) ||
      (p.manufacturer || '').toLowerCase().includes(q) ||
      (p.modelNumber || '').toLowerCase().includes(q) ||
      (p.skuOrId || '').toLowerCase().includes(q)
    );
  });

  useEffect(() => {
    if (projectId) {
      fetchProducts();
    }
  }, [projectId]);

  return (
    <div className="space-y-6">
      {/* Add Product Modal */}
      {isAdding && (
        <div className="fixed inset-0 bg-black/50 backdrop-blur-sm z-50 flex items-center justify-center">
          <div className="bg-white rounded-2xl shadow-2xl w-full max-w-lg p-6 border border-gray-100">
            <div className="flex items-center justify-between mb-6">
              <div>
                <h2 className="text-xl font-bold text-gray-900">Add New Product</h2>
                <p className="text-sm text-gray-500 mt-1">Only Part Description is required</p>
              </div>
              <button onClick={() => setIsAdding(false)} className="p-1 hover:bg-gray-100 rounded-lg">
                <X size={20} className="text-gray-400" />
              </button>
            </div>
            <div className="space-y-4">
              {/* Required: Part_Desc → productName */}
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">
                  Part Description <span className="text-red-500">*</span>
                </label>
                <input
                  type="text"
                  value={newProduct.productName}
                  onChange={(e) => setNewProduct({...newProduct, productName: e.target.value})}
                  className="w-full border border-gray-300 rounded-lg p-2.5 focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 outline-none text-sm"
                  placeholder="e.g. BDER51012T0009 Dual Combo Ratchet"
                  autoFocus
                />
              </div>

              {/* E1_Brand → brand */}
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">
                    E1 Brand
                  </label>
                  <input
                    type="text"
                    value={newProduct.brand}
                    onChange={(e) => setNewProduct({...newProduct, brand: e.target.value})}
                    className="w-full border border-gray-300 rounded-lg p-2.5 focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 outline-none text-sm"
                    placeholder="e.g. Nulite(426)"
                  />
                </div>
                {/* Part_Manuf → manufacturer */}
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">
                    Part Manufacturer
                  </label>
                  <input
                    type="text"
                    value={newProduct.manufacturer}
                    onChange={(e) => setNewProduct({...newProduct, manufacturer: e.target.value})}
                    className="w-full border border-gray-300 rounded-lg p-2.5 focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 outline-none text-sm"
                    placeholder="e.g. FlowMate (6345)"
                  />
                </div>
              </div>

              {/* Mfg_Part_Num → modelNumber */}
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">
                  Mfg Part Number
                </label>
                <input
                  type="text"
                  value={newProduct.modelNumber}
                  onChange={(e) => setNewProduct({...newProduct, modelNumber: e.target.value})}
                  className="w-full border border-gray-300 rounded-lg p-2.5 focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 outline-none text-sm"
                  placeholder="e.g. BDER51012T0009"
                />
              </div>

              <div className="bg-gray-50 rounded-lg p-3 border border-gray-200">
                <div className="flex items-start gap-2">
                  <Info size={14} className="text-gray-400 mt-0.5 flex-shrink-0" />
                  <p className="text-xs text-gray-500">
                    Fields left blank will be populated by AI enrichment. You can also upload a CSV with columns: Part_Desc, Mfg_Part_Num, E1_Brand, Unilog_Brand, DIB_Brand, Part_Manuf.
                  </p>
                </div>
              </div>

              <div className="flex gap-3 justify-end pt-2">
                <button
                  onClick={() => setIsAdding(false)}
                  className="px-4 py-2.5 text-gray-600 hover:bg-gray-100 rounded-lg transition-colors text-sm font-medium"
                >
                  Cancel
                </button>
                <button
                  onClick={handleAddProduct}
                  disabled={isSubmitting || !newProduct.productName.trim()}
                  className="px-5 py-2.5 bg-indigo-600 text-white rounded-lg hover:bg-indigo-700 disabled:opacity-50 transition-colors text-sm font-semibold shadow-sm"
                >
                  {isSubmitting ? 'Adding...' : 'Add Product'}
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* CSV Import Modal */}
      {isImporting && (
        <div className="fixed inset-0 bg-black/50 backdrop-blur-sm z-50 flex items-center justify-center">
          <div className="bg-white rounded-2xl shadow-2xl w-full max-w-md p-6 border border-gray-100">
            <div className="flex items-center justify-between mb-6">
              <div>
                <h2 className="text-xl font-bold text-gray-900">Import CSV</h2>
                <p className="text-sm text-gray-500 mt-1">Upload your product dataset</p>
              </div>
              <button onClick={() => { setIsImporting(false); setImportResult(null); }} className="p-1 hover:bg-gray-100 rounded-lg">
                <X size={20} className="text-gray-400" />
              </button>
            </div>

            {importResult ? (
              <div className="space-y-4">
                <div className="bg-green-50 border border-green-200 rounded-lg p-4">
                  <p className="text-sm font-semibold text-green-800">Import Complete!</p>
                  <div className="mt-2 text-sm text-green-700 space-y-1">
                    <p>Total Rows: {importResult.totalRows}</p>
                    <p>Products Created: {importResult.productsCreated || importResult.importedCount}</p>
                    <p>Rows Skipped: {importResult.rowsSkipped || importResult.skippedCount}</p>
                    {importResult.attributesCreated > 0 && <p>Extra Attributes: {importResult.attributesCreated}</p>}
                  </div>
                </div>
                <button
                  onClick={() => { setIsImporting(false); setImportResult(null); }}
                  className="w-full px-4 py-2.5 bg-indigo-600 text-white rounded-lg hover:bg-indigo-700 text-sm font-semibold"
                >
                  Done
                </button>
              </div>
            ) : (
              <div className="space-y-4">
                <div className="bg-gray-50 border-2 border-dashed border-gray-300 rounded-xl p-8 text-center hover:border-indigo-400 transition-colors">
                  <FileSpreadsheet size={32} className="text-gray-400 mx-auto mb-3" />
                  {importFile ? (
                    <div>
                      <p className="text-sm font-medium text-gray-900">{importFile.name}</p>
                      <p className="text-xs text-gray-500 mt-1">{(importFile.size / 1024).toFixed(1)} KB</p>
                    </div>
                  ) : (
                    <div>
                      <p className="text-sm font-medium text-gray-700">Click to select CSV file</p>
                      <p className="text-xs text-gray-500 mt-1">Supports: Part_Desc, Mfg_Part_Num, E1_Brand, Unilog_Brand, DIB_Brand, Part_Manuf</p>
                    </div>
                  )}
                  <input
                    type="file"
                    accept=".csv"
                    onChange={(e) => setImportFile(e.target.files?.[0] || null)}
                    className="absolute inset-0 w-full h-full opacity-0 cursor-pointer"
                  />
                </div>
                <div className="bg-blue-50 rounded-lg p-3 border border-blue-100">
                  <div className="flex items-start gap-2">
                    <Info size={14} className="text-blue-500 mt-0.5 flex-shrink-0" />
                    <div className="text-xs text-blue-700">
                      <p className="font-semibold mb-1">Expected CSV columns:</p>
                      <p><strong>Part_Desc</strong> (required) - Product name/description</p>
                      <p><strong>Mfg_Part_Num</strong> - Manufacturer part number</p>
                      <p><strong>E1_Brand</strong> - Brand name</p>
                      <p><strong>Unilog_Brand</strong> - Alternative brand</p>
                      <p><strong>DIB_Brand</strong> - Alternative brand</p>
                      <p><strong>Part_Manuf</strong> - Manufacturer name</p>
                    </div>
                  </div>
                </div>
                <div className="flex gap-3 justify-end">
                  <button
                    onClick={() => setIsImporting(false)}
                    className="px-4 py-2.5 text-gray-600 hover:bg-gray-100 rounded-lg transition-colors text-sm font-medium"
                  >
                    Cancel
                  </button>
                  <button
                    onClick={handleCsvImport}
                    disabled={isSubmitting || !importFile}
                    className="px-5 py-2.5 bg-indigo-600 text-white rounded-lg hover:bg-indigo-700 disabled:opacity-50 transition-colors text-sm font-semibold shadow-sm flex items-center gap-2"
                  >
                    {isSubmitting ? (
                      <>
                        <RefreshCcw size={16} className="animate-spin" />
                        Importing...
                      </>
                    ) : (
                      <>
                        <Upload size={16} />
                        Import CSV
                      </>
                    )}
                  </button>
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      <div className="flex justify-between items-center">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Product Catalog</h1>
          <p className="text-gray-500 mt-1">Browse and manage enriched product records</p>
        </div>
        <div className="flex gap-3">
          <button
            onClick={fetchProducts}
            className="px-4 py-2.5 bg-white border border-gray-300 text-gray-700 rounded-lg text-sm font-medium hover:bg-gray-50 transition-colors flex items-center gap-2"
          >
            <RefreshCcw size={16} className={isLoading ? "animate-spin" : ""} />
            Refresh
          </button>
          <button
            onClick={() => setIsImporting(true)}
            className="px-4 py-2.5 bg-white border border-gray-300 text-gray-700 rounded-lg text-sm font-medium hover:bg-gray-50 transition-colors flex items-center gap-2"
          >
            <Upload size={16} />
            Import CSV
          </button>
          <button
            onClick={() => setIsAdding(true)}
            className="px-4 py-2.5 bg-indigo-600 text-white rounded-lg text-sm font-semibold hover:bg-indigo-700 transition-colors flex items-center gap-2 shadow-sm"
          >
            <Plus size={16} />
            Add Product
          </button>
        </div>
      </div>

      <div className="bg-white rounded-xl shadow-sm border border-gray-200 flex flex-col min-h-[400px]">
        <div className="p-4 border-b border-gray-200 bg-gray-50/50 rounded-t-xl">
          <div className="relative max-w-md">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" size={16} />
            <input
              type="text"
              placeholder="Search by part description, brand, manufacturer..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="w-full pl-9 pr-4 py-2 border border-gray-300 rounded-lg text-sm bg-white focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500"
            />
          </div>
        </div>
        {error ? (
          <div className="p-8 text-center text-red-600">
            {error}
          </div>
        ) : isLoading ? (
          <div className="p-12 flex justify-center items-center">
            <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-indigo-600"></div>
          </div>
        ) : filteredProducts.length === 0 ? (
          <div className="p-16 flex flex-col items-center justify-center text-gray-500">
            <div className="w-16 h-16 bg-gray-100 rounded-2xl flex items-center justify-center mb-4">
              <Search size={24} className="text-gray-400" />
            </div>
            <p className="text-lg font-medium text-gray-900 mb-1">No products found</p>
            <p className="text-sm text-gray-500">
              {searchQuery ? 'Try a different search term' : 'Click "Add Product" or "Import CSV" to get started'}
            </p>
          </div>
        ) : (
          <>
            <DataTable data={filteredProducts} />
            <div className="px-6 py-4 border-t border-gray-200 flex justify-between items-center text-sm text-gray-500">
              <span>Showing {filteredProducts.length} of {products.length} products</span>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
