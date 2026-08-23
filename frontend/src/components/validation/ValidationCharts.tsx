export function ValidationCharts() {
  // Line chart data points: [label, y%]
  const trendPoints: [string, number][] = [
    ["Apr 20", 76],
    ["Apr 27", 74],
    ["May 4",  77],
    ["May 11", 79],
    ["May 18", 82],
  ];

  // SVG canvas size
  const W = 500, H = 180;
  const padL = 48, padR = 20, padT = 16, padB = 36;
  const chartW = W - padL - padR;
  const chartH = H - padT - padB;

  // Y axis: 0–100%
  const toX = (i: number) => padL + (i / (trendPoints.length - 1)) * chartW;
  const toY = (pct: number) => padT + chartH - (pct / 100) * chartH;

  const polyline = trendPoints.map(([, y], i) => `${toX(i)},${toY(y)}`).join(" ");

  // Donut chart
  const donutData = [
    { label: "Verified", count: 163, pct: 66, color: "#22c55e" },
    { label: "Partially Verified", count: 52, pct: 21, color: "#f59e0b" },
    { label: "Needs Review", count: 21, pct: 9, color: "#ef4444" },
    { label: "Unverified", count: 12, pct: 4, color: "#d1d5db" },
  ];

  const cx = 90, cy = 90, r = 65, innerR = 44;
  let cumAngle = -90;

  function describeArc(startDeg: number, pct: number) {
    const sweep = (pct / 100) * 360;
    const endDeg = startDeg + sweep;
    const toRad = (d: number) => (d * Math.PI) / 180;
    const x1 = cx + r * Math.cos(toRad(startDeg));
    const y1 = cy + r * Math.sin(toRad(startDeg));
    const x2 = cx + r * Math.cos(toRad(endDeg));
    const y2 = cy + r * Math.sin(toRad(endDeg));
    const xi1 = cx + innerR * Math.cos(toRad(endDeg));
    const yi1 = cy + innerR * Math.sin(toRad(endDeg));
    const xi2 = cx + innerR * Math.cos(toRad(startDeg));
    const yi2 = cy + innerR * Math.sin(toRad(startDeg));
    const large = sweep > 180 ? 1 : 0;
    return `M ${x1} ${y1} A ${r} ${r} 0 ${large} 1 ${x2} ${y2} L ${xi1} ${yi1} A ${innerR} ${innerR} 0 ${large} 0 ${xi2} ${yi2} Z`;
  }

  return (
    <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">

      {/* Confidence Trend Line Chart */}
      <div className="bg-white rounded-xl shadow-sm border border-gray-200 p-6">
        <h3 className="text-base font-semibold text-gray-900 mb-4">Confidence Trend</h3>
        <svg viewBox={`0 0 ${W} ${H}`} className="w-full" style={{ height: 200 }}>
          {/* Y-axis gridlines + labels */}
          {[0, 25, 50, 75, 100].map(pct => {
            const y = toY(pct);
            return (
              <g key={pct}>
                <line x1={padL} y1={y} x2={W - padR} y2={y} stroke="#f0f0f0" strokeWidth={1} />
                <text x={padL - 6} y={y + 4} textAnchor="end" fontSize={10} fill="#9ca3af">{pct}%</text>
              </g>
            );
          })}

          {/* X-axis labels */}
          {trendPoints.map(([label], i) => (
            <text key={i} x={toX(i)} y={H - padB + 18} textAnchor="middle" fontSize={10} fill="#9ca3af">{label}</text>
          ))}

          {/* Line */}
          <polyline
            points={polyline}
            fill="none"
            stroke="#3b82f6"
            strokeWidth={2.5}
            strokeLinejoin="round"
            strokeLinecap="round"
          />

          {/* Fill area */}
          <polyline
            points={`${toX(0)},${toY(0)} ${polyline} ${toX(trendPoints.length - 1)},${toY(0)}`}
            fill="rgba(59,130,246,0.07)"
          />

          {/* Dots */}
          {trendPoints.map(([, y], i) => (
            <circle key={i} cx={toX(i)} cy={toY(y)} r={4} fill="#3b82f6" stroke="white" strokeWidth={2} />
          ))}
        </svg>
      </div>

      {/* Validation Status Distribution Donut */}
      <div className="bg-white rounded-xl shadow-sm border border-gray-200 p-6">
        <h3 className="text-base font-semibold text-gray-900 mb-4">Validation Status Distribution</h3>
        <div className="flex items-center gap-8">
          <div className="relative flex-shrink-0">
            <svg width={180} height={180} viewBox="0 0 180 180">
              {donutData.map((seg) => {
                const path = describeArc(cumAngle, seg.pct);
                cumAngle += (seg.pct / 100) * 360;
                return <path key={seg.label} d={path} fill={seg.color} />;
              })}
              <text x={cx} y={cy - 6} textAnchor="middle" fontSize={22} fontWeight="bold" fill="#111827">248</text>
              <text x={cx} y={cy + 14} textAnchor="middle" fontSize={11} fill="#6b7280">Total</text>
            </svg>
          </div>

          <div className="flex-1 space-y-3">
            {donutData.map(seg => (
              <div key={seg.label} className="flex justify-between items-center text-sm">
                <div className="flex items-center gap-2">
                  <span className="w-3 h-3 rounded-full flex-shrink-0" style={{ backgroundColor: seg.color }}></span>
                  <span className="text-gray-600">{seg.label}</span>
                </div>
                <div className="flex items-center gap-3">
                  <span className="font-semibold text-gray-900">{seg.count}</span>
                  <span className="text-gray-400 text-xs w-10 text-right">({seg.pct}%)</span>
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
