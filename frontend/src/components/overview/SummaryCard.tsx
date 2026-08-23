import { Badge } from "@/components/ui/Badge";
import { RadialChart } from "@/components/ui/RadialChart";

export function SummaryCard({ product }: { product: any }) {
  return (
    <div className="bg-white rounded-xl shadow-sm border border-gray-200 p-6 flex justify-between items-center">
      <div>
        <h2 className="text-2xl font-bold text-gray-900 mb-2">{product.productName || product.title}</h2>
        <div className="flex items-center gap-4">
          <span className="text-sm text-gray-500 font-medium">{product.brand}</span>
          {product.category && (
            <>
              <span className="text-gray-300">|</span>
              <span className="text-sm text-gray-500">{product.category}</span>
            </>
          )}
          <Badge status={product.status || 'DRAFT'} />
        </div>
        {(product.conflicts > 0 || product.missingData > 0) && (
          <div className="flex items-center gap-4 mt-3">
            {product.conflicts > 0 && (
              <span className="text-xs font-medium text-red-600 bg-red-50 px-2 py-1 rounded-full">
                {product.conflicts} conflict{product.conflicts > 1 ? 's' : ''}
              </span>
            )}
            {product.missingData > 0 && (
              <span className="text-xs font-medium text-amber-600 bg-amber-50 px-2 py-1 rounded-full">
                {product.missingData} missing
              </span>
            )}
          </div>
        )}
      </div>
      
      <div className="flex items-center gap-6">
        <div className="text-right">
          <div className="text-sm font-semibold text-gray-900">Overall Confidence</div>
          <div className="text-xs text-gray-500 mt-1">Based on {product.fields?.length || 0} data points</div>
        </div>
        <RadialChart value={product.confidence || 0} size={80} strokeWidth={8} />
      </div>
    </div>
  );
}
