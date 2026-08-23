interface ProgressBarProps {
  value: number;
}

export function ProgressBar({ value }: ProgressBarProps) {
  let color = "bg-green-500";
  if (value < 50) color = "bg-red-500";
  else if (value < 80) color = "bg-yellow-500";

  return (
    <div className="flex items-center gap-3">
      <div className="flex-1 h-2 bg-gray-100 rounded-full overflow-hidden">
        <div 
          className={`h-full ${color} rounded-full transition-all duration-500`} 
          style={{ width: `${value}%` }}
        />
      </div>
      <span className="text-sm font-medium text-gray-600 w-9 text-right">
        {value}%
      </span>
    </div>
  );
}
