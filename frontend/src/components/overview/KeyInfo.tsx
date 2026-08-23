import { CheckCircle2 } from "lucide-react";

export function KeyInfo({ product }: { product: any }) {
  const highlights = (product.fields || [])
    .filter((f: any) => f.status === 'Verified' || f.validationStatus === 'PASSED')
    .slice(0, 4);

  return (
    <div className="flex flex-col h-full">
      <div className="flex gap-12 mb-8">
        <div>
          <div className="text-sm text-gray-500 mb-1">Brand</div>
          <div className="font-semibold text-gray-900">{product.brand || '-'}</div>
        </div>
        <div>
          <div className="text-sm text-gray-500 mb-1">Category</div>
          <div className="font-semibold text-gray-900">{product.category || '-'}</div>
        </div>
        {product.modelNumber && (
          <div>
            <div className="text-sm text-gray-500 mb-1">Model</div>
            <div className="font-semibold text-gray-900">{product.modelNumber}</div>
          </div>
        )}
      </div>

      <div className="mb-8 flex-1">
        <h3 className="text-sm font-semibold text-gray-900 mb-2">Description</h3>
        <p className="text-gray-600 text-sm leading-relaxed">
          {product.description || 'No description available.'}
        </p>
      </div>

      <div>
        <h3 className="text-sm font-semibold text-gray-900 mb-3">Verified Highlights</h3>
        {highlights.length > 0 ? (
          <ul className="space-y-3">
            {highlights.map((highlight: any) => (
              <li key={highlight.id} className="flex items-start gap-2 text-sm text-gray-700">
                <CheckCircle2 size={16} className="text-emerald-500 mt-0.5 flex-shrink-0" />
                <span>
                  <span className="font-medium">{highlight.name}:</span> {highlight.value}
                </span>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-sm text-gray-400 italic">No verified highlights yet. Run enrichment to extract data.</p>
        )}
      </div>
    </div>
  );
}
