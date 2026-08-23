import { Filter, Search, ChevronDown } from "lucide-react";

export function FiltersBar() {
  return (
    <div className="p-4 border-b border-gray-200 flex flex-wrap gap-4 items-center bg-gray-50/50 rounded-t-xl">
      <div className="flex-1 min-w-[200px] relative">
        <Search className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" size={16} />
        <input 
          type="text" 
          placeholder="Search products by ID, Title, or Brand..." 
          className="w-full pl-9 pr-4 py-2 border border-gray-300 rounded-lg text-sm bg-white focus:outline-none focus:ring-2 focus:ring-blue-500"
        />
      </div>
      
      <div className="flex flex-wrap gap-3">
        <Dropdown label="Category" />
        <Dropdown label="Brand" />
        <Dropdown label="Confidence" />
        <Dropdown label="Validation" />
      </div>

      <div className="w-px h-8 bg-gray-300 mx-2 hidden md:block"></div>

      <button className="px-4 py-2 border border-gray-300 bg-white rounded-lg text-sm font-medium flex items-center gap-2 hover:bg-gray-50 transition-colors">
        <Filter size={16} />
        More Filters
      </button>
    </div>
  );
}

function Dropdown({ label }: { label: string }) {
  return (
    <button className="px-4 py-2 border border-gray-300 bg-white rounded-lg text-sm font-medium flex items-center gap-2 hover:bg-gray-50 transition-colors">
      {label}
      <ChevronDown size={14} className="text-gray-500" />
    </button>
  );
}
