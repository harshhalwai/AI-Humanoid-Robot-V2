import React, { useEffect, useState } from 'react';
import { RefreshCw, Volume2 } from 'lucide-react';
import AudioMonitorCard from '../components/AudioMonitorCard';
import LiveActivityFeed from '../components/LiveActivityFeed';
import { useRobot } from '../context/RobotContext';
import { api } from '../services/api';

export default function AudioLogsPage() {
  const { logs, pipelineState } = useRobot();
  const [records, setRecords] = useState([]);
  const [loading, setLoading] = useState(true);

  const fetchAudio = async () => {
    setLoading(true);
    try {
      const data = await api.getAudioRecords({ limit: 50 });
      setRecords(data);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchAudio();
  }, []);

  return (
    <div className="space-y-6">
      <AudioMonitorCard pipelineState={pipelineState} />

      <div className="rounded-2xl bg-[#FFFFFF] dark:bg-[#0F1624] border border-[#E2E8F0] dark:border-[#1E293B] p-5">
        <div className="flex items-center justify-between mb-4">
          <div className="flex items-center gap-2">
            <Volume2 className="w-4 h-4 text-[#10B981]" />
            <h3 className="text-sm font-semibold">Audio Transmission & Playback Records</h3>
          </div>
          <button
            onClick={fetchAudio}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl border border-[#E2E8F0] dark:border-[#1E293B] text-xs"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            Refresh
          </button>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="text-[#64748B] dark:text-[#94A3B8] border-b border-[#E2E8F0] dark:border-[#1E293B]">
              <tr>
                <th className="py-2.5 pr-4">Time</th>
                <th className="py-2.5 pr-4">Device</th>
                <th className="py-2.5 pr-4">Direction</th>
                <th className="py-2.5 pr-4">Format</th>
                <th className="py-2.5 pr-4">Duration</th>
                <th className="py-2.5 pr-4">Size</th>
                <th className="py-2.5 pr-4">Status</th>
                <th className="py-2.5">Playback</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#E2E8F0] dark:divide-[#1E293B]">
              {loading ? (
                <tr>
                  <td colSpan={8} className="py-6 text-center text-[#64748B]">
                    Loading audio records...
                  </td>
                </tr>
              ) : records.length === 0 ? (
                <tr>
                  <td colSpan={8} className="py-6 text-center text-[#64748B]">
                    No audio records captured yet.
                  </td>
                </tr>
              ) : (
                records.map((rec) => (
                  <tr key={rec.audio_id}>
                    <td className="py-2.5 pr-4 whitespace-nowrap">
                      {new Date(rec.created_at).toLocaleTimeString()}
                    </td>
                    <td className="py-2.5 pr-4 font-mono">{rec.device_id}</td>
                    <td className="py-2.5 pr-4">{rec.audio_type}</td>
                    <td className="py-2.5 pr-4">
                      {rec.audio_format} ({rec.sample_rate}Hz)
                    </td>
                    <td className="py-2.5 pr-4">{rec.duration.toFixed(2)}s</td>
                    <td className="py-2.5 pr-4">{(rec.byte_size / 1024).toFixed(1)} KB</td>
                    <td className="py-2.5 pr-4">
                      <span className="px-2 py-0.5 rounded-full bg-emerald-500/15 text-[#10B981] font-semibold">
                        {rec.processing_status}
                      </span>
                    </td>
                    <td className="py-2.5">
                      {rec.has_file ? (
                        <audio
                          controls
                          preload="none"
                          src={api.getAudioDownloadUrl(rec.audio_id)}
                          className="h-7 w-44"
                        />
                      ) : (
                        <span className="text-[#64748B]">
                          {rec.processing_status === 'EXPIRED' ? 'Expired' : 'Not retained'}
                        </span>
                      )}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      <LiveActivityFeed logs={logs} maxHeight="360px" showFilters={true} />
    </div>
  );
}
