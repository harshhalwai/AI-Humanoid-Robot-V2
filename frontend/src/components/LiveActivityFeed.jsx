import React, { useMemo, useState } from 'react';
import { Search, Terminal } from 'lucide-react';

const LEVEL_FILTERS = ['ALL', 'INFO', 'WARNING', 'ERROR'];
const TYPE_FILTERS = ['ALL', 'DEVICE', 'AUDIO', 'AI', 'CONNECTION'];

export default function LiveActivityFeed({ logs = [], maxHeight = '360px', showFilters = true }) {
  const [levelFilter, setLevelFilter] = useState('ALL');
  const [typeFilter, setTypeFilter] = useState('ALL');
  const [search, setSearch] = useState('');
  const [page, setPage] = useState(1);
  const pageSize = 25;

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return logs.filter((log) => {
      if (levelFilter !== 'ALL' && log.log_level !== levelFilter) return false;
      if (typeFilter !== 'ALL' && log.event_type !== typeFilter) return false;
      if (q) {
        const hay = `${log.message} ${log.device_id || ''} ${log.event_type}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [logs, levelFilter, typeFilter, search]);

  const totalPages = Math.max(1, Math.ceil(filtered.length / pageSize));
  const safePage = Math.min(page, totalPages);
  const paged = filtered.slice((safePage - 1) * pageSize, safePage * pageSize);

  const levelColor = (lvl) => {
    if (lvl === 'ERROR') return 'text-rose-500';
    if (lvl === 'WARNING') return 'text-[#F59E0B]';
    return 'text-[#10B981]';
  };

  return (
    <div className="rounded-2xl bg-[#FFFFFF] dark:bg-[#0F1624] border border-[#E2E8F0] dark:border-[#1E293B] p-5">
      <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
        <div className="flex items-center gap-2">
          <Terminal className="w-4 h-4 text-[#10B981]" />
          <h3 className="font-semibold text-sm">Live Activity Console</h3>
          <span className="text-xs text-[#64748B] dark:text-[#94A3B8]">
            ({filtered.length} events)
          </span>
        </div>

        {showFilters && (
          <div className="flex flex-wrap items-center gap-2">
            <div className="relative">
              <Search className="w-3.5 h-3.5 absolute left-2.5 top-1/2 -translate-y-1/2 text-[#64748B]" />
              <input
                type="text"
                value={search}
                onChange={(e) => {
                  setSearch(e.target.value);
                  setPage(1);
                }}
                placeholder="Search logs..."
                className="pl-8 pr-3 py-1.5 rounded-xl bg-[#F8FAFC] dark:bg-[#090D16] border border-[#E2E8F0] dark:border-[#1E293B] text-xs"
              />
            </div>

            <select
              value={levelFilter}
              onChange={(e) => {
                setLevelFilter(e.target.value);
                setPage(1);
              }}
              className="px-2.5 py-1.5 rounded-xl bg-[#F8FAFC] dark:bg-[#090D16] border border-[#E2E8F0] dark:border-[#1E293B] text-xs"
            >
              {LEVEL_FILTERS.map((l) => (
                <option key={l} value={l}>
                  Level: {l}
                </option>
              ))}
            </select>

            <select
              value={typeFilter}
              onChange={(e) => {
                setTypeFilter(e.target.value);
                setPage(1);
              }}
              className="px-2.5 py-1.5 rounded-xl bg-[#F8FAFC] dark:bg-[#090D16] border border-[#E2E8F0] dark:border-[#1E293B] text-xs"
            >
              {TYPE_FILTERS.map((t) => (
                <option key={t} value={t}>
                  Type: {t}
                </option>
              ))}
            </select>
          </div>
        )}
      </div>

      <div
        className="rounded-xl bg-[#090D16] text-[#F8FAFC] p-3.5 font-mono text-xs overflow-y-auto space-y-1.5 border border-[#1E293B]"
        style={{ maxHeight }}
      >
        {paged.length === 0 ? (
          <div className="text-[#94A3B8] py-6 text-center">
            Waiting for real-time robot events...
          </div>
        ) : (
          paged.map((log) => {
            const ts = new Date(log.timestamp).toLocaleTimeString([], { hour12: false });
            return (
              <div key={log.id} className="flex items-start gap-2 leading-relaxed">
                <span className="text-[#94A3B8] shrink-0">[{ts}]</span>
                <span className={`font-semibold shrink-0 ${levelColor(log.log_level)}`}>
                  [{log.event_type}]
                </span>
                {log.device_id && (
                  <span className="text-[#14B8A6] shrink-0">({log.device_id})</span>
                )}
                <span className="break-words">{log.message}</span>
              </div>
            );
          })
        )}
      </div>

      {showFilters && totalPages > 1 && (
        <div className="mt-3 flex items-center justify-between text-xs text-[#64748B] dark:text-[#94A3B8]">
          <span>
            Page {safePage} of {totalPages}
          </span>
          <div className="flex gap-2">
            <button
              disabled={safePage <= 1}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
              className="px-2.5 py-1 rounded-lg border border-[#E2E8F0] dark:border-[#1E293B] disabled:opacity-40"
            >
              Prev
            </button>
            <button
              disabled={safePage >= totalPages}
              onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
              className="px-2.5 py-1 rounded-lg border border-[#E2E8F0] dark:border-[#1E293B] disabled:opacity-40"
            >
              Next
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
