interface ProgressBarProps {
  value: number;
  showLabel?: boolean;
}

export function ProgressBar({ value, showLabel = true }: ProgressBarProps) {
  let color = "bg-emerald-500";
  if (value < 50) color = "bg-red-500";
  else if (value < 70) color = "bg-amber-500";
  else if (value < 85) color = "bg-blue-500";

  return (
    <div className="flex items-center gap-2">
      <div className="flex-1 h-1.5 bg-gray-100 rounded-full overflow-hidden">
        <div 
          className={`h-full ${color} rounded-full transition-all duration-500`} 
          style={{ width: `${Math.min(value, 100)}%` }}
        />
      </div>
      {showLabel && (
        <span className="text-xs font-semibold text-gray-500 w-8 text-right">
          {Math.round(value)}%
        </span>
      )}
    </div>
  );
}
