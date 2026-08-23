import { ProductDetails } from "@/types";
import { CheckCircle2 } from "lucide-react";

export function KeyInfo({ product }: { product: ProductDetails }) {
  // Extract just the "Verified" specifications for the Highlights checklist
  const highlights = product.fields
    .filter(f => f.group === "Specifications" && f.validationStatus === "Verified")
    .slice(0, 4);

  return (
    <div className="flex flex-col h-full">
      <div className="flex gap-12 mb-8">
        <div>
          <div className="text-sm text-gray-500 mb-1">Brand</div>
          <div className="font-semibold text-gray-900">{product.brand}</div>
        </div>
        <div>
          <div className="text-sm text-gray-500 mb-1">Category</div>
          <div className="font-semibold text-gray-900">{product.category}</div>
        </div>
      </div>

      <div className="mb-8 flex-1">
        <h3 className="text-sm font-semibold text-gray-900 mb-2">Description</h3>
        <p className="text-gray-600 text-sm leading-relaxed">
          {product.description}
        </p>
      </div>

      <div>
        <h3 className="text-sm font-semibold text-gray-900 mb-3">Verified Highlights</h3>
        <ul className="space-y-3">
          {highlights.map((highlight) => (
            <li key={highlight.id} className="flex items-start gap-2 text-sm text-gray-700">
              <CheckCircle2 size={16} className="text-green-500 mt-0.5 flex-shrink-0" />
              <span>
                <span className="font-medium">{highlight.name}:</span> {highlight.value}
              </span>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
