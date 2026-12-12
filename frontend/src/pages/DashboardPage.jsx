import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { Plus, RefreshCw } from 'lucide-react';
import AudioMonitorCard from '../components/AudioMonitorCard';
import DeviceCard from '../components/DeviceCard';
import HeroBanner from '../components/HeroBanner';
import KpiCards from '../components/KpiCards';
import LiveActivityFeed from '../components/LiveActivityFeed';
import RegisterDeviceModal from '../components/RegisterDeviceModal';
import { useRobot } from '../context/RobotContext';

export default function DashboardPage() {
  const { overview, devices, messages, logs, pipelineState, refreshAll } = useRobot();
  const [modalOpen, setModalOpen] = useState(false);

  const userMessages = messages.filter((m) => m.sender === 'USER').slice(-5).reverse();
  const aiMessages = messages.filter((m) => m.sender === 'AI').slice(-5).reverse();

  return (
    <div className="space-y-6">
      <HeroBanner overview={overview} />
      <KpiCards overview={overview} />
      <AudioMonitorCard pipelineState={pipelineState} />

      {/* Devices Section */}
      <section className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-base font-semibold">Connected & Registered Devices</h3>
            <p className="text-xs text-[#64748B] dark:text-[#94A3B8]">
              Live hardware and simulator status from PostgreSQL & WebSocket telemetry.
            </p>
          </div>
          <div className="flex items-center gap-2">
            <button
              onClick={refreshAll}
              className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl border border-[#E2E8F0] dark:border-[#1E293B] bg-[#FFFFFF] dark:bg-[#0F1624] text-xs font-medium hover:border-[#10B981]"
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

        {devices.length === 0 ? (
          <div className="rounded-2xl bg-[#FFFFFF] dark:bg-[#0F1624] border border-dashed border-[#E2E8F0] dark:border-[#1E293B] p-8 text-center">
            <p className="text-sm font-medium">No devices registered yet</p>
            <p className="text-xs text-[#64748B] dark:text-[#94A3B8] mt-1">
              Register your ESP32 DevKit V1 or run the Python ESP32 simulator to see live connections here.
            </p>
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
            {devices.map((dev) => (
              <DeviceCard key={dev.device_id} device={dev} />
            ))}
          </div>
        )}
      </section>

      {/* Split Recent Conversation Preview */}
      <section className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="rounded-2xl bg-[#FFFFFF] dark:bg-[#0F1624] border border-[#E2E8F0] dark:border-[#1E293B] p-5">
          <div className="flex items-center justify-between mb-3">
            <h3 className="text-sm font-semibold">Recent User Questions</h3>
            <Link to="/console" className="text-xs text-[#10B981] hover:underline">
              Open Live Console
            </Link>
          </div>
          <div className="space-y-2.5">
            {userMessages.length === 0 ? (
              <p className="text-xs text-[#64748B] dark:text-[#94A3B8] py-4 text-center">
                No recognized speech transcripts yet.
              </p>
            ) : (
              userMessages.map((m) => (
                <div
                  key={m.id}
                  className="p-3 rounded-xl bg-[#F8FAFC] dark:bg-[#090D16] border border-[#E2E8F0] dark:border-[#1E293B] text-xs"
                >
                  <div className="flex items-center justify-between text-[#64748B] dark:text-[#94A3B8] mb-1">
                    <span className="font-mono">{m.device_id}</span>
                    <span>{new Date(m.timestamp).toLocaleTimeString()}</span>
                  </div>
                  <p className="text-sm">{m.message_text}</p>
                </div>
              ))
            )}
          </div>
        </div>

        <div className="rounded-2xl bg-[#FFFFFF] dark:bg-[#0F1624] border border-[#E2E8F0] dark:border-[#1E293B] p-5">
          <div className="flex items-center justify-between mb-3">
            <h3 className="text-sm font-semibold">Recent Gemini AI Responses</h3>
            <Link to="/conversations" className="text-xs text-[#10B981] hover:underline">
              All Conversations
            </Link>
          </div>
          <div className="space-y-2.5">
            {aiMessages.length === 0 ? (
              <p className="text-xs text-[#64748B] dark:text-[#94A3B8] py-4 text-center">
                No AI responses generated yet.
              </p>
            ) : (
              aiMessages.map((m) => (
                <div
                  key={m.id}
                  className="p-3 rounded-xl bg-[#F8FAFC] dark:bg-[#090D16] border border-[#E2E8F0] dark:border-[#1E293B] text-xs"
                >
                  <div className="flex items-center justify-between text-[#64748B] dark:text-[#94A3B8] mb-1">
                    <span className="px-2 py-0.5 rounded-full bg-emerald-500/15 text-[#10B981] font-semibold">
                      Audio: {m.audio_status}
                    </span>
                    <span>{new Date(m.timestamp).toLocaleTimeString()}</span>
                  </div>
                  <p className="text-sm">{m.message_text}</p>
                </div>
              ))
            )}
          </div>
        </div>
      </section>

      <LiveActivityFeed logs={logs} maxHeight="320px" showFilters={false} />

      <RegisterDeviceModal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        onRegistered={refreshAll}
      />
    </div>
  );
}
