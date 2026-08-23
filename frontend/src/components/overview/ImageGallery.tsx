"use client";

import { useState } from "react";

export function ImageGallery({ images }: { images: string[] }) {
  const [mainImage, setMainImage] = useState(images[0]);

  if (!images || images.length === 0) {
    return (
      <div className="bg-gray-100 rounded-xl aspect-square flex items-center justify-center text-gray-400">
        No Images Available
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-4">
      {/* Main Image */}
      <div className="bg-gray-100 rounded-xl aspect-square overflow-hidden border border-gray-200">
        <img 
          src={mainImage} 
          alt="Product" 
          className="w-full h-full object-cover"
        />
      </div>
      
      {/* Thumbnails */}
      <div className="flex gap-4 overflow-x-auto pb-2">
        {images.map((img, idx) => (
          <button 
            key={idx}
            onClick={() => setMainImage(img)}
            className={`relative w-20 h-20 rounded-lg overflow-hidden border-2 flex-shrink-0 transition-all ${
              mainImage === img ? "border-blue-500 shadow-sm" : "border-transparent opacity-70 hover:opacity-100"
            }`}
          >
            <img src={img} alt={`Thumbnail ${idx + 1}`} className="w-full h-full object-cover" />
          </button>
        ))}
      </div>
    </div>
  );
}
