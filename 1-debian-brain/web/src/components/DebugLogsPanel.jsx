import React, { useState } from 'react'
import { RefreshCw, Trash2, ChevronDown, ChevronRight } from 'lucide-react'

export default function DebugLogsPanel({ debugLogs, onRefresh, onClear }) {
  const [openIdx, setOpenIdx] = useState(null)

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-sm font-semibold uppercase tracking-wider text-zinc-300">
            24-Hour Detailed Debug Logs ({debugLogs.length})
          </h2>
          <p className="text-xs text-zinc-500">
            Separate from chat history. Automatically pruned after 24 hours.
          </p>
        </div>
        <div className="flex gap-2">
          <button onClick={onRefresh} className="px-3 py-1.5 rounded-lg bg-zinc-900 border border-zinc-800 hover:bg-zinc-800 text-xs flex items-center gap-1.5">
            <RefreshCw className="w-3.5 h-3.5" /> Refresh
          </button>
          <button onClick={onClear} className="px-3 py-1.5 rounded-lg bg-rose-900/40 border border-rose-800 hover:bg-rose-800/60 text-rose-300 text-xs flex items-center gap-1.5">
            <Trash2 className="w-3.5 h-3.5" /> Clear
          </button>
        </div>
      </div>

      {debugLogs.length === 0 ? (
        <div className="bg-zinc-900/60 border border-zinc-800 rounded-2xl p-8 text-center text-xs text-zinc-500">
          No debug logs recorded in the last 24 hours.
        </div>
      ) : (
        <div className="space-y-2">
          {debugLogs.map((entry, idx) => {
            const isOpen = openIdx === idx
            return (
              <div key={idx} className="bg-zinc-900/70 border border-zinc-800 rounded-xl overflow-hidden text-xs">
                <button
                  onClick={() => setOpenIdx(isOpen ? null : idx)}
                  className="w-full px-4 py-3 flex flex-wrap items-center justify-between gap-2 text-left hover:bg-zinc-800/40"
                >
                  <div className="flex items-center gap-2 min-w-0">
                    {isOpen ? <ChevronDown className="w-4 h-4 text-zinc-400 shrink-0" /> : <ChevronRight className="w-4 h-4 text-zinc-400 shrink-0" />}
                    <span className="font-mono text-zinc-500">{(entry.iso || '').slice(11, 19)}</span>
                    <span className="text-zinc-100 truncate max-w-md">{entry.transcript}</span>
                  </div>
                  <div className="flex items-center gap-2 text-[11px]">
                    {entry.matched_action && <span className="px-2 py-0.5 rounded bg-cyan-500/15 text-cyan-300">{entry.matched_action}</span>}
                    {entry.used_secondary && <span className="px-2 py-0.5 rounded bg-violet-500/20 text-violet-300">Dual Model</span>}
                    <span className="text-zinc-400 font-mono">{entry.latency_ms}ms</span>
                  </div>
                </button>
                {isOpen && (
                  <pre className="p-4 bg-zinc-950 border-t border-zinc-800 text-[11px] text-zinc-300 overflow-x-auto max-h-96">
                    {JSON.stringify(entry, null, 2)}
                  </pre>
                )}
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}
