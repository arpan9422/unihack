import { CheckCircle2, AlertCircle, HelpCircle, XCircle } from "lucide-react";

interface BadgeProps {
  status?: string;
  variant?: string;
  children?: React.ReactNode;
}

export function Badge({ status, variant, children }: BadgeProps) {
  const getStatusStyles = (s?: string) => {
    const val = s || variant || '';
    switch (val) {
      case 'Verified':
      case 'VERIFIED':
      case 'success':
      case 'PASSED':
        return "bg-emerald-50 text-emerald-700 border-emerald-200";
      case 'Partially Verified':
      case 'PARTIALLY_VERIFIED':
      case 'info':
      case 'ENRICHED':
      case 'IN_PROGRESS':
      case 'RUNNING':
      case 'WARNING':
        return "bg-blue-50 text-blue-700 border-blue-200";
      case 'Needs Review':
      case 'NEEDS_REVIEW':
      case 'warning':
      case 'OPEN':
      case 'DRAFT':
      case 'QUEUED':
        return "bg-amber-50 text-amber-700 border-amber-200";
      case 'Unverified':
      case 'UNVERIFIED':
      case 'UNVERIFIED':
      case 'MISSING':
      case 'FAILED':
        return "bg-gray-50 text-gray-600 border-gray-200";
      case 'CONFLICT':
      case 'COMPLETED_WITH_CONFLICTS':
        return "bg-red-50 text-red-700 border-red-200";
      case 'COMPLETED':
        return "bg-emerald-50 text-emerald-700 border-emerald-200";
      case 'CANCELLED':
        return "bg-gray-50 text-gray-500 border-gray-200";
      default:
        return "bg-gray-50 text-gray-600 border-gray-200";
    }
  };

  const getStatusIcon = (s?: string) => {
    const val = s || variant || '';
    switch (val) {
      case 'Verified':
      case 'VERIFIED':
      case 'success':
      case 'PASSED':
      case 'COMPLETED':
        return <CheckCircle2 size={12} />;
      case 'Needs Review':
      case 'NEEDS_REVIEW':
      case 'warning':
      case 'OPEN':
      case 'DRAFT':
        return <AlertCircle size={12} />;
      case 'Unverified':
      case 'UNVERIFIED':
      case 'MISSING':
      case 'FAILED':
      case 'CANCELLED':
        return <XCircle size={12} />;
      default:
        return <HelpCircle size={12} />;
    }
  };

  const displayText = children || status?.replace(/_/g, ' ') || variant || '';
  const val = status || variant || '';

  return (
    <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium border ${getStatusStyles(val)}`}>
      {getStatusIcon(val)}
      {displayText}
    </span>
  );
}
