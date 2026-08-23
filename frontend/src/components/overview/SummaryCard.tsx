import { ProductDetails } from "@/types";
import { Badge } from "@/components/ui/Badge";
import { RadialChart } from "@/components/ui/RadialChart";

export function SummaryCard({ product }: { product: ProductDetails }) {
  return (
    <div className="bg-white rounded-xl shadow-sm border border-gray-200 p-6 flex justify-between items-center">
      <div>
        <h2 className="text-2xl font-bold text-gray-900 mb-2">{product.title}</h2>
        <div className="flex items-center gap-4">
          <span className="text-sm text-gray-500 font-medium">ID: {product.id}</span>
          <Badge status={product.validationStatus} />
        </div>
      </div>
      
      <div className="flex items-center gap-6">
        <div className="text-right">
          <div className="text-sm font-semibold text-gray-900">Overall Confidence</div>
          <div className="text-xs text-gray-500 mt-1">Based on {product.fields.length} data points</div>
        </div>
        <RadialChart value={product.confidence} size={80} strokeWidth={8} />
      </div>
    </div>
  );
}
