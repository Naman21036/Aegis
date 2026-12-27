"use client";

import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { ENTITY_SERIES, LATENCY_SERIES, VOLUME_SERIES } from "@/lib/mock";

const tooltipStyle = {
  background: "var(--panel)",
  border: "1px solid var(--line)",
  borderRadius: 12,
  color: "var(--ink)",
};

export function VolumeChart() {
  return (
    <div className="h-64">
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart data={VOLUME_SERIES}>
          <CartesianGrid stroke="var(--line)" vertical={false} />
          <XAxis dataKey="hour" stroke="var(--mute)" fontSize={11} />
          <YAxis stroke="var(--mute)" fontSize={11} />
          <Tooltip contentStyle={tooltipStyle} />
          <Area type="monotone" dataKey="requests" stroke="var(--brass)" fill="var(--brass)" fillOpacity={0.18} />
          <Area type="monotone" dataKey="blocked" stroke="var(--rose)" fill="var(--rose)" fillOpacity={0.12} />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}

export function EntityChart() {
  return (
    <div className="h-64">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={ENTITY_SERIES} layout="vertical" margin={{ left: 16 }}>
          <CartesianGrid stroke="var(--line)" horizontal={false} />
          <XAxis type="number" stroke="var(--mute)" fontSize={11} />
          <YAxis type="category" dataKey="name" stroke="var(--mute)" fontSize={11} width={72} />
          <Tooltip contentStyle={tooltipStyle} />
          <Bar dataKey="value" fill="var(--steel)" radius={[0, 8, 8, 0]} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

export function LatencyChart() {
  return (
    <div className="h-72">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={LATENCY_SERIES}>
          <CartesianGrid stroke="var(--line)" vertical={false} />
          <XAxis dataKey="bucket" stroke="var(--mute)" fontSize={11} />
          <YAxis stroke="var(--mute)" fontSize={11} />
          <Tooltip contentStyle={tooltipStyle} />
          <Bar dataKey="detect" stackId="a" fill="var(--brass)" />
          <Bar dataKey="policy" stackId="a" fill="var(--steel)" />
          <Bar dataKey="provider" stackId="a" fill="var(--jade)" />
          <Bar dataKey="scan" stackId="a" fill="var(--amber)" radius={[8, 8, 0, 0]} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
