import { ValidationStatus } from "@/types";
import { CheckCircle2, AlertCircle, HelpCircle, XCircle } from "lucide-react";

interface BadgeProps {
  status: ValidationStatus;
}

export function Badge({ status }: BadgeProps) {
  const styles = {
    "Verified": "bg-green-100 text-green-700 border-green-200",
    "Partially Verified": "bg-blue-100 text-blue-700 border-blue-200",
    "Needs Review": "bg-yellow-100 text-yellow-700 border-yellow-200",
    "Unverified": "bg-gray-100 text-gray-700 border-gray-200"
  };

  const icons = {
    "Verified": <CheckCircle2 size={14} />,
    "Partially Verified": <HelpCircle size={14} />,
    "Needs Review": <AlertCircle size={14} />,
    "Unverified": <XCircle size={14} />
  };

  return (
    <span className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium border ${styles[status]}`}>
      {icons[status]}
      {status}
    </span>
  );
}
