'use client';

import Link from "next/link";
import { useParams, usePathname } from "next/navigation";
import { 
  LayoutDashboard, 
  List, 
  Sparkles, 
  CheckCircle, 
  Share2, 
  FileText, 
  BarChart, 
  Settings,
  LogOut,
  Box
} from "lucide-react";
import { useAuth } from "@/lib/auth-context";

export function Sidebar() {
  const params = useParams();
  const pathname = usePathname();
  const { logout, userId } = useAuth();
  
  const productId = params.id as string;
  const baseUrl = productId ? `/products/${productId}` : '';

  const globalNav = [
    { name: "Catalog", href: "/catalog", icon: List },
  ];

  const productNav = [
    { name: "Overview", href: `${baseUrl}`, icon: LayoutDashboard },
    { name: "Enrichment", href: `${baseUrl}/enrichment`, icon: Sparkles },
    { name: "Validation", href: `${baseUrl}/validation`, icon: CheckCircle },
    { name: "Knowledge Graph", href: `${baseUrl}/knowledge-graph`, icon: Share2 },
    { name: "Sources", href: `${baseUrl}/sources`, icon: FileText },
    { name: "Reports", href: `${baseUrl}/reports`, icon: BarChart },
  ];

  const navItems = productId ? [...globalNav, ...productNav] : globalNav;

  return (
    <aside className="w-64 bg-[var(--sidebar)] text-[var(--sidebar-foreground)] flex flex-col min-h-screen border-r border-gray-800">
      <div className="p-6 flex items-center gap-3 border-b border-gray-800">
        <div className="w-9 h-9 bg-gradient-to-br from-indigo-500 to-purple-600 rounded-xl flex items-center justify-center shadow-lg shadow-indigo-500/25">
          <Box className="w-5 h-5 text-white" />
        </div>
        <div>
          <span className="font-bold text-lg tracking-tight">PRISM</span>
          <span className="text-xs text-gray-400 block -mt-1">Product Intelligence</span>
        </div>
      </div>
      
      <nav className="flex-1 py-4">
        <ul className="space-y-1 px-3">
          {navItems.map((item) => {
            const Icon = item.icon;
            const isActive = pathname === item.href || (item.href !== '/catalog' && pathname === item.href);
            return (
              <li key={item.name}>
                <Link 
                  href={item.href}
                  className={`flex items-center gap-3 px-3 py-2.5 text-sm font-medium rounded-lg transition-all ${
                    isActive 
                      ? 'bg-indigo-600/20 text-indigo-400 border border-indigo-500/20' 
                      : 'text-gray-400 hover:bg-white/5 hover:text-white'
                  }`}
                >
                  <Icon size={18} className={isActive ? 'text-indigo-400' : ''} />
                  {item.name}
                </Link>
              </li>
            );
          })}
        </ul>
      </nav>

      <div className="p-4 border-t border-gray-800">
        <button 
          onClick={logout}
          className="flex items-center gap-3 w-full text-left text-sm font-medium text-gray-400 hover:text-white hover:bg-white/5 px-3 py-2.5 rounded-lg transition-colors"
        >
          <LogOut size={18} />
          Logout
        </button>
        <div className="mt-3 flex items-center gap-3 px-3 py-2">
          <div className="w-8 h-8 rounded-full bg-gradient-to-br from-indigo-500 to-purple-600 flex items-center justify-center text-white font-bold text-xs uppercase overflow-hidden">
            {userId?.substring(0,2) || 'U'}
          </div>
          <div className="text-sm truncate pr-2">
            <p className="font-semibold text-white truncate text-xs">User</p>
            <p className="text-gray-500 text-xs truncate font-mono">{userId?.split('-')[0]}</p>
          </div>
        </div>
      </div>
    </aside>
  );
}
