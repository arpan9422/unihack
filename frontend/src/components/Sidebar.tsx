import Link from "next/link";
import { 
  LayoutDashboard, 
  List, 
  Sparkles, 
  CheckCircle, 
  Share2, 
  FileText, 
  BarChart, 
  Settings 
} from "lucide-react";

const navItems = [
  { name: "Overview", href: "/", icon: LayoutDashboard },
  { name: "Catalog", href: "/catalog", icon: List },
  { name: "Enrichment", href: "/enrichment", icon: Sparkles },
  { name: "Validation", href: "/validation", icon: CheckCircle },
  { name: "Knowledge Graph", href: "/knowledge-graph", icon: Share2 },
  { name: "Sources", href: "/sources", icon: FileText },
  { name: "Reports", href: "/reports", icon: BarChart },
  { name: "Settings", href: "/settings", icon: Settings },
];

export function Sidebar() {
  return (
    <aside className="w-64 bg-[var(--sidebar)] text-[var(--sidebar-foreground)] flex flex-col min-h-screen">
      <div className="p-6 font-bold text-xl flex items-center gap-2 border-b border-gray-800">
        <Sparkles className="text-blue-400" />
        <span>PRISM AI</span>
      </div>
      
      <nav className="flex-1 py-4">
        <ul className="space-y-1">
          {navItems.map((item) => {
            const Icon = item.icon;
            return (
              <li key={item.name}>
                <Link 
                  href={item.href}
                  className="flex items-center gap-3 px-6 py-3 text-sm font-medium hover:bg-gray-800 hover:text-white transition-colors"
                >
                  <Icon size={18} />
                  {item.name}
                </Link>
              </li>
            );
          })}
        </ul>
      </nav>

      <div className="p-6 border-t border-gray-800 flex items-center gap-3">
        <div className="w-8 h-8 rounded-full bg-blue-500 flex items-center justify-center text-white font-bold">
          P1
        </div>
        <div className="text-sm">
          <p className="font-semibold text-white">Owner</p>
          <p className="text-gray-400 text-xs">P1 Account</p>
        </div>
      </div>
    </aside>
  );
}
