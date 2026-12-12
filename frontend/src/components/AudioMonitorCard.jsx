import React from 'react';
import { Volume2, Mic, Cpu, Speaker } from 'lucide-react';

export default function AudioMonitorCard({ pipelineState }) {
  const stages = [
    { label: 'Incoming Audio', value: pipelineState.incomingAudio, icon: Mic },
    { label: 'Speech Recognition', value: pipelineState.sttStatus, icon: Cpu },
    { label: 'Outgoing Audio', value: pipelineState.outgoingAudio, icon: Volume2 },
    { label: 'Playback Status', value: pipelineState.playbackStatus, icon: Speaker },
  ];

  const badgeStyle = (val) => {
    if (['COMPLETED', 'PLAYED', 'SENT', 'GENERATED', 'RECEIVED'].includes(val)) {
      return 'bg-emerald-500/15 text-[#059669] dark:text-[#10B981]';
    }
    if (['TRANSCRIBING', 'GENERATING_AI', 'GENERATING_TTS', 'STREAMED_TO_ESP32', 'QUEUED', 'PLAYING'].includes(val)) {
      return 'bg-amber-500/15 text-[#F59E0B]';
    }
    if (val === 'FAILED') {
      return 'bg-rose-500/15 text-rose-500';
    }
    return 'bg-slate-500/15 text-[#64748B] dark:text-[#94A3B8]';
  };

  return (
    <div className="rounded-2xl bg-[#FFFFFF] dark:bg-[#0F1624] border border-[#E2E8F0] dark:border-[#1E293B] p-5">
      <div className="flex flex-wrap items-center justify-between gap-2 mb-4">
        <h3 className="font-semibold text-sm">Real-Time Audio Monitor</h3>
        <div className="flex items-center gap-3 text-xs text-[#64748B] dark:text-[#94A3B8]">
          <span>Format: <strong className="text-[#0F172A] dark:text-[#F8FAFC]">{pipelineState.lastFormat}</strong></span>
          <span>
            Duration:{' '}
            <strong className="text-[#0F172A] dark:text-[#F8FAFC]">
              {pipelineState.lastDuration != null ? `${pipelineState.lastDuration}s` : '—'}
            </strong>
          </span>
        </div>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
        {stages.map(({ label, value, icon: Icon }) => (
          <div
            key={label}
            className="p-3 rounded-xl bg-[#F8FAFC] dark:bg-[#090D16] border border-[#E2E8F0] dark:border-[#1E293B] flex items-center justify-between gap-2"
          >
            <div className="flex items-center gap-2 min-w-0">
              <Icon className="w-4 h-4 text-[#14B8A6] shrink-0" />
              <span className="text-xs font-medium truncate">{label}</span>
            </div>
            <span className={`px-2 py-0.5 rounded-full text-[11px] font-semibold shrink-0 ${badgeStyle(value)}`}>
              {value}
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}
