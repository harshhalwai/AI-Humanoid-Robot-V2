import React, { useEffect, useState } from 'react';
import { Bot, MessageSquare, User } from 'lucide-react';
import { api } from '../services/api';

export default function ConversationsPage() {
  const [conversations, setConversations] = useState([]);
  const [selected, setSelected] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    async function load() {
      try {
        const list = await api.getConversations({ limit: 50 });
        setConversations(list);
        if (list.length > 0) {
          const detail = await api.getConversation(list[0].id);
          setSelected(detail);
        }
      } finally {
        setLoading(false);
      }
    }
    load();
  }, []);

  const selectConversation = async (id) => {
    const detail = await api.getConversation(id);
    setSelected(detail);
  };

  if (loading) {
    return <div className="p-6 text-sm text-[#64748B]">Loading conversations...</div>;
  }

  return (
    <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
      {/* List */}
      <div className="rounded-2xl bg-[#FFFFFF] dark:bg-[#0F1624] border border-[#E2E8F0] dark:border-[#1E293B] p-4 space-y-2 max-h-[680px] overflow-y-auto">
        <h2 className="text-sm font-semibold px-2 pb-2 border-b border-[#E2E8F0] dark:border-[#1E293B]">
          Sessions ({conversations.length})
        </h2>
        {conversations.length === 0 ? (
          <p className="text-xs text-[#64748B] dark:text-[#94A3B8] py-8 text-center">
            No conversations stored yet.
          </p>
        ) : (
          conversations.map((c) => (
            <button
              key={c.id}
              onClick={() => selectConversation(c.id)}
              className={`w-full text-left p-3 rounded-xl border transition-colors ${
                selected?.id === c.id
                  ? 'bg-emerald-500/10 border-emerald-500/40'
                  : 'bg-[#F8FAFC] dark:bg-[#090D16] border-[#E2E8F0] dark:border-[#1E293B] hover:border-emerald-500/30'
              }`}
            >
              <div className="flex items-center justify-between text-xs">
                <span className="font-mono font-semibold text-[#10B981]">{c.device_id}</span>
                <span className="text-[#64748B] dark:text-[#94A3B8]">
                  {c.message_count} msgs
                </span>
              </div>
              <p className="text-xs text-[#64748B] dark:text-[#94A3B8] mt-1 truncate">
                {c.last_message_preview || c.session_id}
              </p>
              <div className="mt-1.5 flex items-center justify-between text-[10px] text-[#64748B] dark:text-[#94A3B8]">
                <span>Lang: {c.language?.toUpperCase()}</span>
                <span>{new Date(c.started_at).toLocaleString()}</span>
              </div>
            </button>
          ))
        )}
      </div>

      {/* Transcript View */}
      <div className="lg:col-span-2 rounded-2xl bg-[#FFFFFF] dark:bg-[#0F1624] border border-[#E2E8F0] dark:border-[#1E293B] p-5 max-h-[680px] overflow-y-auto">
        {!selected ? (
          <div className="h-full flex flex-col items-center justify-center py-16 text-xs text-[#64748B] dark:text-[#94A3B8]">
            <MessageSquare className="w-8 h-8 mb-2 opacity-40" />
            Select a conversation session to view its full transcript.
          </div>
        ) : (
          <div className="space-y-4">
            <div className="pb-3 border-b border-[#E2E8F0] dark:border-[#1E293B] flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="font-semibold text-sm">Session: {selected.session_id}</h3>
                <p className="text-xs text-[#64748B] dark:text-[#94A3B8]">
                  Device: {selected.device_id} • Started: {new Date(selected.started_at).toLocaleString()}
                </p>
              </div>
              <span className="px-2.5 py-1 rounded-full text-xs font-semibold bg-emerald-500/15 text-[#10B981]">
                {selected.status}
              </span>
            </div>

            <div className="space-y-3">
              {selected.messages.map((m) => (
                <div
                  key={m.id}
                  className={`flex gap-3 ${m.sender === 'AI' ? 'justify-start' : 'justify-end'}`}
                >
                  <div
                    className={`max-w-[85%] rounded-2xl p-3.5 text-sm border ${
                      m.sender === 'AI'
                        ? 'bg-emerald-500/10 border-emerald-500/25'
                        : 'bg-[#F8FAFC] dark:bg-[#090D16] border-[#E2E8F0] dark:border-[#1E293B]'
                    }`}
                  >
                    <div className="flex items-center gap-2 text-[11px] text-[#64748B] dark:text-[#94A3B8] mb-1">
                      {m.sender === 'AI' ? (
                        <Bot className="w-3.5 h-3.5 text-[#10B981]" />
                      ) : (
                        <User className="w-3.5 h-3.5 text-[#3B82F6]" />
                      )}
                      <span className="font-semibold">{m.sender}</span>
                      <span>• {new Date(m.timestamp).toLocaleTimeString()}</span>
                      {m.audio_status !== 'NONE' && <span>• Audio: {m.audio_status}</span>}
                    </div>
                    <p className="leading-relaxed">{m.message_text}</p>
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
