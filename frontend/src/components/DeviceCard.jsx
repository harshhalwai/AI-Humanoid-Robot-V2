import React from 'react';
import { Link } from 'react-router-dom';
import { Battery, Cpu, FlaskConical, Globe, Radio, Wifi } from 'lucide-react';

function formatDurationSince(isoDate, status) {
  if (!isoDate || status !== 'ONLINE') return '—';
  const sec = Math.max(0, Math.floor((Date.now() - new Date(isoDate).getTime()) / 1000));
  if (sec < 60) return `${sec}s`;
  const m = Math.floor(sec / 60);
  if (m < 60) return `${m}m ${sec % 60}s`;
  const h = Math.floor(m / 60);
  return `${h}h ${m % 60}m`;
}

export default function DeviceCard({ device }) {
  const isOnline = device.connection_status === 'ONLINE';
  const isSim = device.device_type === 'simulator';

  return (
    <div className="rounded-2xl bg-[#FFFFFF] dark:bg-[#0F1624] border border-[#E2E8F0] dark:border-[#1E293B] p-5 flex flex-col justify-between gap-4 hover:border-emerald-500/50 transition-colors">
      <div>
        <div className="flex items-start justify-between gap-2">
          <div className="min-w-0">
            <div className="flex items-center gap-2 flex-wrap">
              <h3 className="font-semibold text-base truncate">{device.device_name}</h3>
              {isSim ? (
                <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-semibold bg-amber-500/15 text-[#F59E0B]">
                  <FlaskConical className="w-3 h-3" />
                  SIMULATOR
                </span>
              ) : (
                <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-semibold bg-blue-500/15 text-[#3B82F6]">
                  <Cpu className="w-3 h-3" />
                  ESP32
                </span>
              )}
            </div>
            <p className="text-xs text-[#64748B] dark:text-[#94A3B8] font-mono mt-0.5">
              {device.device_id}
            </p>
          </div>

          <span
            className={`px-2.5 py-1 rounded-full text-xs font-semibold shrink-0 ${
              isOnline
                ? 'bg-emerald-500/15 text-[#059669] dark:text-[#10B981]'
                : 'bg-slate-500/15 text-[#64748B] dark:text-[#94A3B8]'
            }`}
          >
            {device.connection_status}
          </span>
        </div>

        <div className="mt-4 grid grid-cols-2 gap-2.5 text-xs">
          <div className="flex items-center gap-1.5 text-[#64748B] dark:text-[#94A3B8]">
            <Globe className="w-3.5 h-3.5 shrink-0" />
            <span className="truncate">{device.ip_address || 'Unknown IP'}</span>
          </div>
          <div className="flex items-center gap-1.5 text-[#64748B] dark:text-[#94A3B8]">
            <Radio className="w-3.5 h-3.5 shrink-0" />
            <span className="truncate">FW {device.firmware_version}</span>
          </div>
          <div className="flex items-center gap-1.5 text-[#64748B] dark:text-[#94A3B8]">
            <Wifi className="w-3.5 h-3.5 shrink-0" />
            <span>{device.wifi_signal != null ? `${device.wifi_signal} dBm` : 'N/A'}</span>
          </div>
          <div className="flex items-center gap-1.5 text-[#64748B] dark:text-[#94A3B8]">
            <Battery className="w-3.5 h-3.5 shrink-0" />
            <span>{device.battery_level != null ? `${device.battery_level}%` : 'USB / AC'}</span>
          </div>
        </div>
      </div>

      <div className="pt-3 border-t border-[#E2E8F0] dark:border-[#1E293B] flex items-center justify-between text-xs">
        <div className="text-[#64748B] dark:text-[#94A3B8]">
          <div>State: <span className="font-medium text-[#0F172A] dark:text-[#F8FAFC]">{device.operating_state}</span></div>
          <div>
            Duration: {formatDurationSince(device.connected_at, device.connection_status)}
          </div>
        </div>

        <Link
          to={`/devices/${encodeURIComponent(device.device_id)}`}
          className="px-3 py-1.5 rounded-xl bg-emerald-500/15 text-[#059669] dark:text-[#10B981] font-medium hover:bg-emerald-500/25 transition-colors"
        >
          Details
        </Link>
      </div>
    </div>
  );
}
