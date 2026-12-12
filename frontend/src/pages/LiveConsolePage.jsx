import React from 'react';
import { Bot, User } from 'lucide-react';
import AudioMonitorCard from '../components/AudioMonitorCard';
import LiveActivityFeed from '../components/LiveActivityFeed';
import { useRobot } from '../context/RobotContext';

export default function LiveConsolePage() {
  const { messages, logs, pipelineState } = useRobot();

  const userMessages = messages.filter((m) => m.sender === 'USER').slice().reverse();
  const aiMessages = messages.filter((m) => m.sender === 'AI').slice().reverse();

  return (
    <div className="space-y-6">
      <AudioMonitorCard pipelineState={pipelineState} />

      {/* Dual Conversation Panels */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        {/* LEFT PANEL: USER INPUT */}
        <div className="rounded-2xl bg-[#FFFFFF] dark:bg-[#0F1624] border border-[#E2E8F0] dark:border-[#1E293B] flex flex-col overflow-hidden">
          <div className="px-5 py-3.5 border-b border-[#E2E8F0] dark:border-[#1E293B] flex items-center justify-between bg-blue-500/5">
            <div className="flex items-center gap-2">
              <User className="w-4 h-4 text-[#3B82F6]" />
              <span className="font-semibold text-sm tracking-wide">USER INPUT</span>
            </div>
            <span className="text-xs text-[#64748B] dark:text-[#94A3B8]">
              Speech Recognized ({userMessages.length})
            </span>
          </div>

          <div className="p-4 space-y-3 max-h-[420px] overflow-y-auto">
            {userMessages.length === 0 ? (
              <p className="text-xs text-[#64748B] dark:text-[#94A3B8] py-8 text-center">
                Waiting for voice questions from ESP32 or simulator...
              </p>
            ) : (
              userMessages.map((msg) => (
                <div
                  key={msg.id}
                  className="p-3.5 rounded-xl bg-[#F8FAFC] dark:bg-[#090D16] border border-[#E2E8F0] dark:border-[#1E293B] space-y-2"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-[#64748B] dark:text-[#94A3B8]">
                    <span className="font-mono text-[#3B82F6]">{msg.device_id}</span>
                    <span>{new Date(msg.timestamp).toLocaleTimeString()}</span>
                  </div>
                  <p className="text-sm leading-relaxed">{msg.message_text}</p>
                  <div className="flex flex-wrap items-center gap-2 text-[11px]">
                    <span className="px-2 py-0.5 rounded-full bg-blue-500/15 text-[#3B82F6] font-medium">
                      Lang: {msg.language?.toUpperCase()}
                    </span>
                    <span className="px-2 py-0.5 rounded-full bg-emerald-500/15 text-[#10B981] font-medium">
                      Status: {msg.processing_status}
                    </span>
                    <span className="px-2 py-0.5 rounded-full bg-slate-500/15 text-[#64748B] dark:text-[#94A3B8]">
                      Audio: {msg.audio_status}
                    </span>
                  </div>
                </div>
              ))
            )}
          </div>
        </div>

        {/* RIGHT PANEL: AI OUTPUT */}
        <div className="rounded-2xl bg-[#FFFFFF] dark:bg-[#0F1624] border border-[#E2E8F0] dark:border-[#1E293B] flex flex-col overflow-hidden">
          <div className="px-5 py-3.5 border-b border-[#E2E8F0] dark:border-[#1E293B] flex items-center justify-between bg-emerald-500/5">
            <div className="flex items-center gap-2">
              <Bot className="w-4 h-4 text-[#10B981]" />
              <span className="font-semibold text-sm tracking-wide">AI OUTPUT</span>
            </div>
            <span className="text-xs text-[#64748B] dark:text-[#94A3B8]">
              Gemini Responses ({aiMessages.length})
            </span>
          </div>

          <div className="p-4 space-y-3 max-h-[420px] overflow-y-auto">
            {aiMessages.length === 0 ? (
              <p className="text-xs text-[#64748B] dark:text-[#94A3B8] py-8 text-center">
                Waiting for Gemini AI responses...
              </p>
            ) : (
              aiMessages.map((msg) => (
                <div
                  key={msg.id}
                  className="p-3.5 rounded-xl bg-[#F8FAFC] dark:bg-[#090D16] border border-[#E2E8F0] dark:border-[#1E293B] space-y-2"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-[#64748B] dark:text-[#94A3B8]">
                    <span className="font-mono text-[#10B981]">{msg.device_id}</span>
                    <span>{new Date(msg.timestamp).toLocaleTimeString()}</span>
                  </div>
                  <p className="text-sm leading-relaxed">{msg.message_text}</p>
                  <div className="flex flex-wrap items-center gap-2 text-[11px]">
                    <span className="px-2 py-0.5 rounded-full bg-purple-500/15 text-[#8B5CF6] font-medium">
                      Status: {msg.processing_status}
                    </span>
                    <span className="px-2 py-0.5 rounded-full bg-emerald-500/15 text-[#10B981] font-medium">
                      Playback: {msg.audio_status}
                    </span>
                    {msg.processing_duration != null && (
                      <span className="px-2 py-0.5 rounded-full bg-teal-500/15 text-[#14B8A6]">
                        {msg.processing_duration}s
                      </span>
                    )}
                  </div>
                </div>
              ))
            )}
          </div>
        </div>
      </div>

      {/* Real-time Event Stream */}
      <LiveActivityFeed logs={logs} maxHeight="380px" showFilters={true} />
    </div>
  );
}
