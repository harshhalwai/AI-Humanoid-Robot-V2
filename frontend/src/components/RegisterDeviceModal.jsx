import React, { useState } from 'react';
import { Check, Copy, KeyRound, X } from 'lucide-react';
import { api } from '../services/api';

export default function RegisterDeviceModal({ open, onClose, onRegistered }) {
  const [deviceId, setDeviceId] = useState('esp32-robot-01');
  const [deviceName, setDeviceName] = useState('Aura Humanoid Head');
  const [deviceType, setDeviceType] = useState('esp32');
  const [firmwareVersion, setFirmwareVersion] = useState('2.0.0');
  const [rotateToken, setRotateToken] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');
  const [result, setResult] = useState(null);
  const [copied, setCopied] = useState(false);

  if (!open) return null;

  const handleSubmit = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    setError('');
    try {
      const res = await api.registerDevice({
        device_id: deviceId.trim(),
        device_name: deviceName.trim(),
        device_type: deviceType,
        firmware_version: firmwareVersion.trim() || '2.0.0',
        rotate_token: rotateToken,
      });
      setResult(res);
      onRegistered?.();
    } catch (err) {
      setError(err?.response?.data?.detail || 'Failed to register device');
    } finally {
      setSubmitting(false);
    }
  };

  const handleCopy = async () => {
    if (!result?.api_token) return;
    await navigator.clipboard.writeText(result.api_token);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const handleClose = () => {
    setResult(null);
    setError('');
    onClose();
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4">
      <div className="w-full max-w-md rounded-2xl bg-[#FFFFFF] dark:bg-[#0F1624] border border-[#E2E8F0] dark:border-[#1E293B] p-6 shadow-2xl">
        <div className="flex items-center justify-between mb-4">
          <h3 className="text-lg font-semibold flex items-center gap-2">
            <KeyRound className="w-5 h-5 text-[#10B981]" />
            Register Robot Controller
          </h3>
          <button onClick={handleClose} className="p-1 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800">
            <X className="w-5 h-5" />
          </button>
        </div>

        {result ? (
          <div className="space-y-4">
            <div className="p-3.5 rounded-xl bg-emerald-500/10 border border-emerald-500/30 text-sm">
              <p className="font-semibold text-[#059669] dark:text-[#10B981]">Device Registered!</p>
              <p className="text-xs text-[#64748B] dark:text-[#94A3B8] mt-1">
                Copy this API token into your ESP32 firmware or simulator config. For security, it will not be shown again.
              </p>
            </div>
            <div className="p-3 rounded-xl bg-[#F8FAFC] dark:bg-[#090D16] border border-[#E2E8F0] dark:border-[#1E293B] flex items-center justify-between gap-2">
              <code className="text-xs font-mono break-all select-all">{result.api_token}</code>
              <button
                onClick={handleCopy}
                className="p-2 rounded-lg bg-emerald-500/15 text-[#10B981] shrink-0"
                title="Copy API token"
              >
                {copied ? <Check className="w-4 h-4" /> : <Copy className="w-4 h-4" />}
              </button>
            </div>
            <button
              onClick={handleClose}
              className="w-full py-2.5 rounded-xl bg-[#059669] hover:bg-[#10B981] text-white font-medium text-sm"
            >
              Done
            </button>
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="space-y-4">
            {error && (
              <div className="p-3 rounded-xl bg-rose-500/10 border border-rose-500/30 text-xs text-rose-500">
                {error}
              </div>
            )}
            <div>
              <label className="block text-xs font-medium mb-1">Device ID</label>
              <input
                type="text"
                required
                pattern="^[a-zA-Z0-9_\-]+$"
                value={deviceId}
                onChange={(e) => setDeviceId(e.target.value)}
                className="w-full px-3 py-2 rounded-xl bg-[#F8FAFC] dark:bg-[#090D16] border border-[#E2E8F0] dark:border-[#1E293B] text-sm"
                placeholder="esp32-robot-01"
              />
            </div>
            <div>
              <label className="block text-xs font-medium mb-1">Device Name</label>
              <input
                type="text"
                required
                value={deviceName}
                onChange={(e) => setDeviceName(e.target.value)}
                className="w-full px-3 py-2 rounded-xl bg-[#F8FAFC] dark:bg-[#090D16] border border-[#E2E8F0] dark:border-[#1E293B] text-sm"
              />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-medium mb-1">Device Type</label>
                <select
                  value={deviceType}
                  onChange={(e) => setDeviceType(e.target.value)}
                  className="w-full px-3 py-2 rounded-xl bg-[#F8FAFC] dark:bg-[#090D16] border border-[#E2E8F0] dark:border-[#1E293B] text-sm"
                >
                  <option value="esp32">ESP32 Hardware</option>
                  <option value="simulator">ESP32 Simulator</option>
                </select>
              </div>
              <div>
                <label className="block text-xs font-medium mb-1">Firmware Version</label>
                <input
                  type="text"
                  value={firmwareVersion}
                  onChange={(e) => setFirmwareVersion(e.target.value)}
                  className="w-full px-3 py-2 rounded-xl bg-[#F8FAFC] dark:bg-[#090D16] border border-[#E2E8F0] dark:border-[#1E293B] text-sm"
                />
              </div>
            </div>
            <label className="flex items-center gap-2 text-xs text-[#64748B] dark:text-[#94A3B8] cursor-pointer">
              <input
                type="checkbox"
                checked={rotateToken}
                onChange={(e) => setRotateToken(e.target.checked)}
                className="rounded border-slate-400 text-[#10B981]"
              />
              <span>Rotate API token if this Device ID is already registered</span>
            </label>
            <button
              type="submit"
              disabled={submitting}
              className="w-full py-2.5 rounded-xl bg-[#059669] hover:bg-[#10B981] text-white font-medium text-sm disabled:opacity-50"
            >
              {submitting ? 'Registering...' : 'Register & Generate Token'}
            </button>
          </form>
        )}
      </div>
    </div>
  );
}
