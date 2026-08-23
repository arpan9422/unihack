import { Search } from "lucide-react";

interface FiltersBarProps {
  searchQuery?: string;
  onSearchChange?: (query: string) => void;
}

export function FiltersBar({ searchQuery = '', onSearchChange }: FiltersBarProps) {
  return (
    <div className="p-4 border-b border-gray-200 flex flex-wrap gap-4 items-center bg-gray-50/50 rounded-t-xl">
      <div className="flex-1 min-w-[200px] relative">
        <Search className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" size={16} />
        <input 
          type="text" 
          placeholder="Search products by name, brand, or category..." 
          value={searchQuery}
          onChange={(e) => onSearchChange?.(e.target.value)}
          className="w-full pl-9 pr-4 py-2 border border-gray-300 rounded-lg text-sm bg-white focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 transition-colors"
        />
      </div>
    </div>
  );
}
