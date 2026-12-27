import {
  Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import ChartCard from "./ChartCard";

const AXIS = { fontSize: 11, fill: "rgb(var(--ink-500))" };
const GRID = "rgb(var(--cream-300))";
const TOOLTIP_STYLE = {
  backgroundColor: "#FFFFFF",
  borderColor: "rgb(var(--cream-300))",
  borderRadius: "12px",
  boxShadow: "0 8px 20px rgba(12, 27, 61, 0.08)",
  fontSize: "12px",
  color: "rgb(var(--ink-900))",
};
const pctTip = (v) => [`${Number(v).toFixed(1)}%`, "Score"];

/** Horizontal-friendly bar chart of percentages; bars under 50% are highlighted in crimson rose. */
export function PercentBarChart({ title, subtitle, data, nameKey, valueKey = "percentage", threshold = 50 }) {
  const tilt = (data?.length || 0) > 3;
  return (
    <ChartCard title={title} subtitle={subtitle} empty={!data?.length}>
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} margin={{ top: 8, right: 8, left: -16, bottom: 0 }}>
          <CartesianGrid strokeDasharray="3 3" vertical={false} stroke={GRID} />
          <XAxis
            dataKey={nameKey}
            tick={AXIS}
            axisLine={{ stroke: "rgb(var(--ink-400))" }}
            tickLine={false}
            interval={0}
            angle={tilt ? -30 : 0}
            textAnchor={tilt ? "end" : "middle"}
            height={tilt ? 60 : 30}
            tickFormatter={(v) => (String(v).length > 16 ? `${String(v).slice(0, 15)}…` : v)}
          />
          <YAxis domain={[0, 100]} tick={AXIS} axisLine={{ stroke: "rgb(var(--ink-400))" }} tickLine={false} unit="%" />
          <Tooltip formatter={pctTip} contentStyle={TOOLTIP_STYLE} cursor={{ fill: "rgb(var(--cream-100))" }} />
          {threshold != null && <ReferenceLine y={threshold} stroke="#B89B78" strokeDasharray="4 4" strokeWidth={1.5} />}
          <Bar dataKey={valueKey} radius={[6, 6, 0, 0]} maxBarSize={52}>
            {data?.map((d, i) => (
              <Cell key={i} fill={threshold != null && d[valueKey] < threshold ? "#A62C44" : "rgb(var(--brand-900))"} />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </ChartCard>
  );
}

export function TrendChart({ title, subtitle, data }) {
  const rows = (data || []).map((d, i) => ({ ...d, idx: i + 1 }));
  return (
    <ChartCard title={title} subtitle={subtitle} empty={!rows.length}>
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart data={rows} margin={{ top: 8, right: 12, left: -16, bottom: 0 }}>
          <CartesianGrid strokeDasharray="3 3" vertical={false} stroke={GRID} />
          <XAxis dataKey="idx" tick={AXIS} axisLine={{ stroke: "rgb(var(--ink-400))" }} tickLine={false} tickFormatter={(i) => `#${i}`} />
          <YAxis domain={[0, 100]} tick={AXIS} axisLine={{ stroke: "rgb(var(--ink-400))" }} tickLine={false} unit="%" />
          <Tooltip formatter={pctTip} contentStyle={TOOLTIP_STYLE} labelFormatter={(i) => rows[i - 1]?.assessment_title || ""} />
          <Area
            type="monotone"
            dataKey="percentage"
            stroke="rgb(var(--brand-900))"
            strokeWidth={2.5}
            fill="rgb(var(--brand-900))"
            fillOpacity={0.07}
            dot={{ r: 4.5, fill: "#FFFFFF", stroke: "rgb(var(--brand-900))", strokeWidth: 2.5 }}
            activeDot={{ r: 6, fill: "rgb(var(--brand-900))", stroke: "#FFFFFF", strokeWidth: 2 }}
          />
        </AreaChart>
      </ResponsiveContainer>
    </ChartCard>
  );
}

export function DistributionChart({ title, subtitle, data }) {
  const empty = !data?.some((d) => d.count > 0);
  return (
    <ChartCard title={title} subtitle={subtitle} empty={empty}>
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} margin={{ top: 8, right: 8, left: -20, bottom: 0 }}>
          <CartesianGrid strokeDasharray="3 3" vertical={false} stroke={GRID} />
          <XAxis dataKey="range" tick={AXIS} axisLine={{ stroke: "rgb(var(--ink-400))" }} tickLine={false} unit="%" />
          <YAxis allowDecimals={false} tick={AXIS} axisLine={{ stroke: "rgb(var(--ink-400))" }} tickLine={false} />
          <Tooltip formatter={(v) => [v, "Attempts"]} contentStyle={TOOLTIP_STYLE} cursor={{ fill: "rgb(var(--cream-100))" }} />
          <Bar dataKey="count" fill="rgb(var(--brand-700))" radius={[6, 6, 0, 0]} maxBarSize={56} />
        </BarChart>
      </ResponsiveContainer>
    </ChartCard>
  );
}
