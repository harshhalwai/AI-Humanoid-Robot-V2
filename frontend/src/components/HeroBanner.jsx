import React from 'react';
import { Activity, Cpu, Radio, Clock } from 'lucide-react';

export default function HeroBanner({ overview }) {
  const lastComm = overview?.last_communication
    ? new Date(overview.last_communication).toLocaleString()
    : 'No communication yet';

  return (
    <div className="relative overflow-hidden rounded-2xl bg-gradient-to-r from-[#059669] via-[#10B981] to-[#0D9488] text-white p-6 sm:p-7 shadow-lg">
      <div className="relative z-10 flex flex-col lg:flex-row lg:items-center lg:justify-between gap-6">
        <div>
          <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-white/15 text-xs font-medium mb-3">
            <Radio className="w-3.5 h-3.5 animate-pulse" />
            Real-Time Cloud AI Telemetry
          </span>
          <h2 className="text-2xl sm:text-3xl font-bold tracking-tight">
            AI Humanoid Robot Control Center
          </h2>
          <p className="mt-1.5 text-sm sm:text-base text-emerald-50/90 max-w-2xl">
            Monitor, communicate and manage your intelligent robot in real time.
          </p>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-2 gap-3 shrink-0">
          <div className="rounded-xl bg-white/15 backdrop-blur-sm px-3.5 py-2.5">
            <div className="flex items-center gap-1.5 text-xs text-emerald-100">
              <Activity className="w-3.5 h-3.5" />
              Server Status
            </div>
            <div className="mt-0.5 text-sm font-semibold">
              {overview?.server_status || 'CHECKING'}
            </div>
          </div>

          <div className="rounded-xl bg-white/15 backdrop-blur-sm px-3.5 py-2.5">
            <div className="flex items-center gap-1.5 text-xs text-emerald-100">
              <Cpu className="w-3.5 h-3.5" />
              Connected Devices
            </div>
            <div className="mt-0.5 text-sm font-semibold">
              {overview?.connected_devices ?? 0} / {overview?.total_devices ?? 0}
            </div>
          </div>

          <div className="rounded-xl bg-white/15 backdrop-blur-sm px-3.5 py-2.5">
            <div className="text-xs text-emerald-100">Operating Mode</div>
            <div className="mt-0.5 text-xs font-semibold truncate max-w-[160px]">
              {overview?.current_operating_mode || 'CONTINUOUS_HALF_DUPLEX'}
            </div>
          </div>

          <div className="rounded-xl bg-white/15 backdrop-blur-sm px-3.5 py-2.5">
            <div className="flex items-center gap-1.5 text-xs text-emerald-100">
              <Clock className="w-3.5 h-3.5" />
              Last Communication
            </div>
            <div className="mt-0.5 text-xs font-semibold truncate max-w-[160px]">{lastComm}</div>
          </div>
        </div>
      </div>
    </div>
  );
}
