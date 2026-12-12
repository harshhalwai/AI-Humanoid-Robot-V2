import React, { useEffect, useState } from 'react';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { useTheme } from '../context/ThemeContext';
import { api } from '../services/api';

const PIE_COLORS = ['#10B981', '#3B82F6', '#8B5CF6', '#F59E0B', '#14B8A6'];

export default function AnalyticsPage() {
  const { theme } = useTheme();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);

  const isDark = theme === 'dark';
  const axisTickColor = isDark ? '#94A3B8' : '#64748B';
  const gridColor = isDark ? '#1E293B' : '#E2E8F0';
  const tooltipStyle = {
    backgroundColor: isDark ? '#0F1624' : '#FFFFFF',
    borderColor: isDark ? '#1E293B' : '#E2E8F0',
    color: isDark ? '#F8FAFC' : '#0F172A',
    borderRadius: '12px',
    fontSize: '12px',
  };

  useEffect(() => {
    api
      .getAnalytics()
      .then(setData)
      .finally(() => setLoading(false));
  }, []);

  if (loading) {
    return <div className="p-6 text-sm text-[#64748B]">Loading analytics...</div>;
  }

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-5">
        <div className="rounded-2xl bg-[#FFFFFF] dark:bg-[#0F1624] border border-[#E2E8F0] dark:border-[#1E293B] p-5">
          <h3 className="text-sm font-semibold mb-4">24-Hour Voice Requests & AI Responses</h3>
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data?.timeline_24h || []}>
                <CartesianGrid strokeDasharray="3 3" stroke={gridColor} />
                <XAxis dataKey="hour" tick={{ fontSize: 11, fill: axisTickColor }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: axisTickColor }} />
                <Tooltip contentStyle={tooltipStyle} />
                <Bar dataKey="questions" name="User Questions" fill="#3B82F6" radius={[4, 4, 0, 0]} />
                <Bar dataKey="responses" name="AI Responses" fill="#10B981" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-2xl bg-[#FFFFFF] dark:bg-[#0F1624] border border-[#E2E8F0] dark:border-[#1E293B] p-5">
          <h3 className="text-sm font-semibold mb-4">AI Processing Latency (Seconds)</h3>
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={data?.timeline_24h || []}>
                <CartesianGrid strokeDasharray="3 3" stroke={gridColor} />
                <XAxis dataKey="hour" tick={{ fontSize: 11, fill: axisTickColor }} />
                <YAxis tick={{ fontSize: 11, fill: axisTickColor }} />
                <Tooltip contentStyle={tooltipStyle} />
                <Area
                  type="monotone"
                  dataKey="avg_latency"
                  name="Avg Latency (s)"
                  stroke="#14B8A6"
                  fill="#14B8A633"
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
        <div className="rounded-2xl bg-[#FFFFFF] dark:bg-[#0F1624] border border-[#E2E8F0] dark:border-[#1E293B] p-5">
          <h3 className="text-sm font-semibold mb-4">Language Distribution</h3>
          <div className="h-64">
            {data?.language_breakdown?.length ? (
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={data.language_breakdown}
                    dataKey="count"
                    nameKey="language"
                    outerRadius={85}
                    label
                  >
                    {data.language_breakdown.map((_, idx) => (
                      <Cell key={idx} fill={PIE_COLORS[idx % PIE_COLORS.length]} />
                    ))}
                  </Pie>
                  <Tooltip contentStyle={tooltipStyle} />
                </PieChart>
              </ResponsiveContainer>
            ) : (
              <div className="h-full flex items-center justify-center text-xs text-[#64748B]">
                No language data recorded yet.
              </div>
            )}
          </div>
        </div>

        <div className="rounded-2xl bg-[#FFFFFF] dark:bg-[#0F1624] border border-[#E2E8F0] dark:border-[#1E293B] p-5">
          <h3 className="text-sm font-semibold mb-4">Audio Delivery & Playback Breakdown</h3>
          <div className="h-64">
            {data?.audio_status_breakdown?.length ? (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data.audio_status_breakdown}>
                  <CartesianGrid strokeDasharray="3 3" stroke={gridColor} />
                  <XAxis dataKey="status" tick={{ fontSize: 11, fill: axisTickColor }} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: axisTickColor }} />
                  <Tooltip contentStyle={tooltipStyle} />
                  <Bar dataKey="count" fill="#8B5CF6" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            ) : (
              <div className="h-full flex items-center justify-center text-xs text-[#64748B]">
                No audio records yet.
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
