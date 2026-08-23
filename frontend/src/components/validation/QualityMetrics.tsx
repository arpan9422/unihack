export function QualityMetrics() {
  const metrics = [
    { label: "Total Products", value: "248", sub: null, valueColor: "text-gray-900" },
    { label: "Avg Confidence", value: "82%", sub: null, valueColor: "text-blue-600" },
    { label: "Verified Records", value: "163", sub: "(66%)", valueColor: "text-gray-900" },
  ];

  return (
    <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
      {metrics.map((metric, idx) => (
        <div key={idx} className="bg-white rounded-xl shadow-sm border border-gray-200 p-6">
          <div className="text-sm font-medium text-gray-500 mb-3">{metric.label}</div>
          <div className="flex items-baseline gap-2">
            <span className={`text-4xl font-bold ${metric.valueColor}`}>{metric.value}</span>
            {metric.sub && <span className="text-lg text-gray-400 font-medium">{metric.sub}</span>}
          </div>
        </div>
      ))}
    </div>
  );
}
