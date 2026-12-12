import React, { useState } from 'react';
import { Plus, RefreshCw } from 'lucide-react';
import DeviceCard from '../components/DeviceCard';
import RegisterDeviceModal from '../components/RegisterDeviceModal';
import { useRobot } from '../context/RobotContext';

export default function DevicesPage() {
  const { devices, refreshDevices } = useRobot();
  const [modalOpen, setModalOpen] = useState(false);

  const online = devices.filter((d) => d.connection_status === 'ONLINE');
  const offline = devices.filter((d) => d.connection_status !== 'ONLINE');

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold">Robot Controllers & Simulators</h2>
          <p className="text-xs text-[#64748B] dark:text-[#94A3B8]">
            Manage ESP32 DevKit V1 nodes and clearly labeled test simulators.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={refreshDevices}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl border border-[#E2E8F0] dark:border-[#1E293B] bg-[#FFFFFF] dark:bg-[#0F1624] text-xs font-medium"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            Refresh
          </button>
          <button
            onClick={() => setModalOpen(true)}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-[#059669] hover:bg-[#10B981] text-white text-xs font-medium"
          >
            <Plus className="w-4 h-4" />
            Register Device
          </button>
        </div>
      </div>

      <section className="space-y-3">
        <h3 className="text-sm font-semibold text-[#10B981]">
          Connected Devices ({online.length})
        </h3>
        {online.length === 0 ? (
          <div className="rounded-2xl bg-[#FFFFFF] dark:bg-[#0F1624] border border-[#E2E8F0] dark:border-[#1E293B] p-6 text-xs text-[#64748B] dark:text-[#94A3B8]">
            No devices are currently connected via WebSocket.
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
            {online.map((dev) => (
              <DeviceCard key={dev.device_id} device={dev} />
            ))}
          </div>
        )}
      </section>

      <section className="space-y-3">
        <h3 className="text-sm font-semibold text-[#64748B] dark:text-[#94A3B8]">
          Disconnected / Registered Devices ({offline.length})
        </h3>
        {offline.length === 0 ? (
          <div className="rounded-2xl bg-[#FFFFFF] dark:bg-[#0F1624] border border-[#E2E8F0] dark:border-[#1E293B] p-6 text-xs text-[#64748B] dark:text-[#94A3B8]">
            No disconnected devices recorded.
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
            {offline.map((dev) => (
              <DeviceCard key={dev.device_id} device={dev} />
            ))}
          </div>
        )}
      </section>

      <RegisterDeviceModal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        onRegistered={refreshDevices}
      />
    </div>
  );
}
