import React from 'react';
import { Clock, Cpu, HelpCircle, MessageSquare } from 'lucide-react';

function formatUptime(seconds) {
  if (!seconds && seconds !== 0) return '0s';
  const hrs = Math.floor(seconds / 3600);
  const mins = Math.floor((seconds % 3600) / 60);
  const secs = Math.floor(seconds % 60);
  if (hrs > 0) return `${hrs}h ${mins}m`;
  if (mins > 0) return `${mins}m ${secs}s`;
  return `${secs}s`;
}

export default function KpiCards({ overview }) {
  const cards = [
    {
      label: 'Connected Devices',
      value: overview?.connected_devices ?? 0,
      sub:
        overview?.simulator_devices_online > 0
          ? `${overview.simulator_devices_online} simulator active`
          : `${overview?.total_devices ?? 0} total registered`,
      icon: Cpu,
      color: 'text-[#10B981] bg-emerald-500/15',
    },
    {
      label: 'Total Conversations',
      value: overview?.total_conversations ?? 0,
      sub: 'Persisted voice sessions',
      icon: MessageSquare,
      color: 'text-[#3B82F6] bg-blue-500/15',
    },
    {
      label: 'Questions Processed',
      value: overview?.questions_processed ?? 0,
      sub: `Avg AI time: ${overview?.avg_processing_duration_sec ?? 0}s`,
      icon: HelpCircle,
      color: 'text-[#8B5CF6] bg-purple-500/15',
    },
    {
      label: 'System Uptime',
      value: formatUptime(overview?.uptime_seconds),
      sub: overview?.gemini_configured ? 'Gemini API Ready' : 'Gemini Key Missing',
      icon: Clock,
      color: 'text-[#14B8A6] bg-teal-500/15',
    },
  ];

  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
      {cards.map(({ label, value, sub, icon: Icon, color }) => (
        <div
          key={label}
          className="rounded-2xl bg-[#FFFFFF] dark:bg-[#0F1624] border border-[#E2E8F0] dark:border-[#1E293B] p-5 flex items-start justify-between"
        >
          <div>
            <p className="text-xs font-medium uppercase tracking-wider text-[#64748B] dark:text-[#94A3B8]">
              {label}
            </p>
            <p className="mt-2 text-2xl font-bold">{value}</p>
            <p className="mt-1 text-xs text-[#64748B] dark:text-[#94A3B8]">{sub}</p>
          </div>
          <div className={`p-3 rounded-xl ${color}`}>
            <Icon className="w-5 h-5" />
          </div>
        </div>
      ))}
    </div>
  );
}
