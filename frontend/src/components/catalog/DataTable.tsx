"use client";

import { useRouter } from "next/navigation";
import { Badge } from "@/components/ui/Badge";

interface DataTableProps {
  data: any[];
}

function ConfidenceBar({ value }: { value: number }) {
  const color = value >= 80 ? "bg-emerald-500" : value >= 60 ? "bg-amber-400" : "bg-red-400";
  const textColor = value >= 80 ? "text-emerald-700" : value >= 60 ? "text-amber-600" : "text-red-600";
  return (
    <div className="flex items-center gap-2">
      <div className="flex-1 h-1.5 bg-gray-200 rounded-full overflow-hidden">
        <div className={`h-full rounded-full ${color}`} style={{ width: `${Math.min(value, 100)}%` }} />
      </div>
      <span className={`text-xs font-bold w-8 text-right ${textColor}`}>{value}%</span>
    </div>
  );
}

export function DataTable({ data }: DataTableProps) {
  const router = useRouter();

  return (
    <div className="w-full overflow-x-auto">
      <table className="w-full text-left border-collapse">
        <thead>
          <tr className="border-b border-gray-200 bg-gray-50 text-xs font-semibold text-gray-500 uppercase tracking-wider">
            <th className="px-6 py-3">Part Description</th>
            <th className="px-6 py-3">Mfg Part Number</th>
            <th className="px-6 py-3">E1 Brand</th>
            <th className="px-6 py-3">Part Manufacturer</th>
            <th className="px-6 py-3">Confidence</th>
            <th className="px-6 py-3">Status</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-gray-100 bg-white">
          {data.map((product: any) => (
            <tr 
              key={product.id} 
              onClick={() => router.push(`/products/${product.id}`)}
              className="hover:bg-indigo-50/30 transition-colors cursor-pointer"
            >
              <td className="px-6 py-4">
                <div className="flex items-center gap-3">
                  <div className="w-10 h-10 rounded-lg bg-gradient-to-br from-indigo-100 to-purple-100 flex-shrink-0 overflow-hidden border border-indigo-100 flex items-center justify-center">
                    <span className="text-xs font-bold text-indigo-600">
                      {(product.productName || 'P').substring(0, 2).toUpperCase()}
                    </span>
                  </div>
                  <div>
                    <div className="text-sm font-semibold text-indigo-600 hover:text-indigo-800 line-clamp-1">
                      {product.productName || '-'}
                    </div>
                    {product.skuOrId && (
                      <div className="text-xs text-gray-400 mt-0.5 font-mono">{product.skuOrId}</div>
                    )}
                  </div>
                </div>
              </td>
              <td className="px-6 py-4 text-sm text-gray-600 font-mono">{product.modelNumber || '-'}</td>
              <td className="px-6 py-4 text-sm text-gray-600">{product.brand || '-'}</td>
              <td className="px-6 py-4 text-sm text-gray-600">{product.manufacturer || '-'}</td>
              <td className="px-6 py-4 w-40">
                <ConfidenceBar value={Math.round((product.overallConfidence || 0) * 100)} />
              </td>
              <td className="px-6 py-4">
                <Badge status={product.status} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
