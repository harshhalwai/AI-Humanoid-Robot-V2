import React, { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { ArrowLeft, Cpu, FlaskConical, PowerOff, Send } from 'lucide-react';
import LiveActivityFeed from '../components/LiveActivityFeed';
import { useRobot } from '../context/RobotContext';
import { api } from '../services/api';

const MOTION_COMMANDS = [
  'EYE_LEFT',
  'EYE_RIGHT',
  'EYE_UP',
  'EYE_DOWN',
  'HEAD_LEFT',
  'HEAD_RIGHT',
  'HEAD_NOD',
  'HEAD_SHAKE',
  'SPEAK_START',
  'SPEAK_STOP',
  'IDLE',
];

export default function DeviceDetailPage() {
  const { deviceId } = useParams();
  const { devices, logs, sendMotionCommand, refreshDevices } = useRobot();
  const [device, setDevice] = useState(null);
  const [loading, setLoading] = useState(true);
  const [motionNotice, setMotionNotice] = useState('');

  useEffect(() => {
    const live = devices.find((d) => d.device_id === deviceId);
    if (live) {
      setDevice(live);
      setLoading(false);
    }
  }, [devices, deviceId]);

  useEffect(() => {
    let active = true;
    async function load() {
      try {
        const data = await api.getDevice(deviceId);
        if (active) setDevice(data);
      } finally {
        if (active) setLoading(false);
      }
    }
    load();
    return () => {
      active = false;
    };
  }, [deviceId]);

  const handleDisconnect = async () => {
    await api.disconnectDevice(deviceId, 'Operator forced disconnect');
    const updated = await api.getDevice(deviceId);
    setDevice(updated);
    refreshDevices();
  };

  const triggerMotion = (cmd) => {
    const sent = sendMotionCommand(deviceId, cmd);
    setMotionNotice(sent ? `Dispatched ${cmd}` : 'Dashboard WebSocket not ready');
    setTimeout(() => setMotionNotice(''), 2500);
  };

  if (loading) {
    return <div className="p-8 text-sm text-[#64748B]">Loading device telemetry...</div>;
  }

  if (!device) {
    return (
      <div className="p-8 space-y-3">
        <p className="text-sm text-rose-500">Device not found.</p>
        <Link to="/devices" className="text-xs text-[#10B981] hover:underline">
          Back to Devices
        </Link>
      </div>
    );
  }

  const deviceLogs = logs.filter((l) => l.device_id === device.device_id);
  const isOnline = device.connection_status === 'ONLINE';

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <Link
            to="/devices"
            className="p-2 rounded-xl border border-[#E2E8F0] dark:border-[#1E293B] bg-[#FFFFFF] dark:bg-[#0F1624]"
          >
            <ArrowLeft className="w-4 h-4" />
          </Link>
          <div>
            <div className="flex items-center gap-2">
              <h2 className="text-lg font-bold">{device.device_name}</h2>
              {device.device_type === 'simulator' ? (
                <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-amber-500/15 text-[#F59E0B]">
                  <FlaskConical className="w-3 h-3" />
                  SIMULATOR
                </span>
              ) : (
                <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-blue-500/15 text-[#3B82F6]">
                  <Cpu className="w-3 h-3" />
                  ESP32 HARDWARE
                </span>
              )}
            </div>
            <p className="text-xs font-mono text-[#64748B] dark:text-[#94A3B8]">{device.device_id}</p>
          </div>
        </div>

        {isOnline && (
          <button
            onClick={handleDisconnect}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-rose-500/15 text-rose-500 hover:bg-rose-500/25 text-xs font-semibold"
          >
            <PowerOff className="w-4 h-4" />
            Disconnect Device
          </button>
        )}
      </div>

      {/* Telemetry grid */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
        {[
          ['Connection Status', device.connection_status],
          ['Operating State', device.operating_state],
          ['IP Address', device.ip_address || 'Unknown'],
          ['Firmware Version', device.firmware_version],
          ['Wi-Fi Signal', device.wifi_signal != null ? `${device.wifi_signal} dBm` : 'N/A'],
          ['Battery Level', device.battery_level != null ? `${device.battery_level}%` : 'USB / AC'],
          [
            'Connected At',
            device.connected_at ? new Date(device.connected_at).toLocaleString() : '—',
          ],
          [
            'Last Heartbeat',
            device.last_heartbeat ? new Date(device.last_heartbeat).toLocaleString() : '—',
          ],
        ].map(([k, v]) => (
          <div
            key={k}
            className="rounded-2xl bg-[#FFFFFF] dark:bg-[#0F1624] border border-[#E2E8F0] dark:border-[#1E293B] p-4"
          >
            <div className="text-xs text-[#64748B] dark:text-[#94A3B8]">{k}</div>
            <div className="mt-1 text-sm font-semibold break-all">{v}</div>
          </div>
        ))}
      </div>

      {/* Servo Motion Control Pad */}
      <div className="rounded-2xl bg-[#FFFFFF] dark:bg-[#0F1624] border border-[#E2E8F0] dark:border-[#1E293B] p-5">
        <div className="flex items-center justify-between mb-3">
          <div>
            <h3 className="text-sm font-semibold">Arduino UNO Servo Motion Test</h3>
            <p className="text-xs text-[#64748B] dark:text-[#94A3B8]">
              Sends UART motion command through ESP32 to Arduino UNO R3 servos.
            </p>
          </div>
          {motionNotice && <span className="text-xs text-[#10B981] font-medium">{motionNotice}</span>}
        </div>
        <div className="flex flex-wrap gap-2">
          {MOTION_COMMANDS.map((cmd) => (
            <button
              key={cmd}
              disabled={!isOnline}
              onClick={() => triggerMotion(cmd)}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-mono border border-[#E2E8F0] dark:border-[#1E293B] bg-[#F8FAFC] dark:bg-[#090D16] hover:border-[#10B981] disabled:opacity-40"
            >
              <Send className="w-3 h-3 text-[#10B981]" />
              {cmd}
            </button>
          ))}
        </div>
      </div>

      <LiveActivityFeed logs={deviceLogs} maxHeight="360px" />
    </div>
  );
}
