import { Product } from "@/types";
import { Badge } from "@/components/ui/Badge";

interface DataTableProps {
  data: Product[];
}

function ConfidenceBar({ value }: { value: number }) {
  const color = value >= 80 ? "bg-green-500" : value >= 60 ? "bg-orange-400" : "bg-red-400";
  const textColor = value >= 80 ? "text-green-700" : value >= 60 ? "text-orange-600" : "text-red-600";
  return (
    <div className="flex items-center gap-2">
      <div className="flex-1 h-1.5 bg-gray-200 rounded-full overflow-hidden">
        <div className={`h-full rounded-full ${color}`} style={{ width: `${value}%` }} />
      </div>
      <span className={`text-xs font-bold w-8 text-right ${textColor}`}>{value}%</span>
    </div>
  );
}

export function DataTable({ data }: DataTableProps) {
  return (
    <div className="w-full overflow-x-auto">
      <table className="w-full text-left border-collapse">
        <thead>
          <tr className="border-b border-gray-200 bg-gray-50 text-xs font-semibold text-gray-500 uppercase tracking-wider">
            <th className="px-6 py-3">Product</th>
            <th className="px-6 py-3">Category</th>
            <th className="px-6 py-3">Brand</th>
            <th className="px-6 py-3">Overall Confidence</th>
            <th className="px-6 py-3">Validation Status</th>
            <th className="px-6 py-3">Last Updated</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-gray-100 bg-white">
          {data.map((product) => (
            <tr key={product.id} className="hover:bg-gray-50/50 transition-colors cursor-pointer">
              <td className="px-6 py-3">
                <div className="flex items-center gap-3">
                  <div className="w-10 h-10 rounded bg-gray-100 flex-shrink-0 overflow-hidden border border-gray-200">
                    {product.imageUrl ? (
                      <img src={product.imageUrl} alt={product.title} className="w-full h-full object-cover" />
                    ) : (
                      <div className="w-full h-full flex items-center justify-center">
                        <span className="text-xs font-bold text-gray-400">DIN</span>
                      </div>
                    )}
                  </div>
                  <div>
                    <div className="text-sm font-semibold text-blue-600">{product.id}</div>
                    <div className="text-xs text-gray-500 mt-0.5">{product.title}</div>
                  </div>
                </div>
              </td>
              <td className="px-6 py-3 text-sm text-gray-600">{product.category}</td>
              <td className="px-6 py-3 text-sm text-gray-600">{product.brand}</td>
              <td className="px-6 py-3 w-44">
                <ConfidenceBar value={product.confidence} />
              </td>
              <td className="px-6 py-3">
                <Badge status={product.validationStatus} />
              </td>
              <td className="px-6 py-3 text-sm text-gray-500 whitespace-nowrap">
                {product.lastUpdated}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
