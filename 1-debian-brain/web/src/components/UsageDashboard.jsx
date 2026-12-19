import React, { memo } from 'react'
import { Activity, Zap, Clock, Wrench, RefreshCw } from 'lucide-react'

function UsageDashboard({ usage, onRefresh }) {
  if (!usage) {
    return <div className="text-sm text-zinc-500 p-8 text-center">Loading usage stats...</div>
  }

  const cards = [
    { label: 'Total Tokens', value: usage.total_tokens.toLocaleString(), sub: `${usage.total_prompt_tokens.toLocaleString()} in / ${usage.total_completion_tokens.toLocaleString()} out`, icon: Activity, color: 'text-cyan-400' },
    { label: 'Avg Speed', value: `${usage.avg_tokens_per_sec} tok/s`, sub: 'Ollama generation rate', icon: Zap, color: 'text-amber-400' },
    { label: 'Avg Latency', value: `${usage.avg_latency_ms} ms`, sub: `${usage.total_requests} total requests`, icon: Clock, color: 'text-emerald-400' },
    { label: 'Tool Calls', value: usage.tool_calls, sub: 'Alarm / Plugin / Dual / Search', icon: Wrench, color: 'text-violet-400' },
  ]

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h2 className="text-sm font-semibold uppercase tracking-wider text-zinc-400">
          Token & Performance Usage
        </h2>
        <button
          onClick={onRefresh}
          className="px-3 py-1.5 rounded-lg bg-zinc-900 border border-zinc-800 hover:bg-zinc-800 text-xs flex items-center gap-1.5"
        >
          <RefreshCw className="w-3.5 h-3.5" /> Refresh
        </button>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {cards.map(({ label, value, sub, icon: Icon, color }) => (
          <div key={label} className="bg-zinc-900/70 border border-zinc-800 rounded-2xl p-5">
            <div className="flex items-center justify-between mb-2">
              <span className="text-xs text-zinc-400">{label}</span>
              <Icon className={`w-4 h-4 ${color}`} />
            </div>
            <div className="text-2xl font-bold text-zinc-100">{value}</div>
            <div className="text-[11px] text-zinc-500 mt-1">{sub}</div>
          </div>
        ))}
      </div>

      <div className="bg-zinc-900/70 border border-zinc-800 rounded-2xl p-6">
        <h3 className="text-xs font-semibold uppercase tracking-wider text-zinc-400 mb-3">
          Breakdown by Model
        </h3>
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
          {Object.entries(usage.by_model || {}).map(([model, info]) => (
            <div key={model} className="p-3 rounded-xl bg-zinc-950 border border-zinc-800 flex justify-between text-xs">
              <span className="font-mono text-cyan-300">{model}</span>
              <span className="text-zinc-400">{info.requests} req • {info.tokens.toLocaleString()} tok</span>
            </div>
          ))}
        </div>
      </div>

      <div className="bg-zinc-900/70 border border-zinc-800 rounded-2xl p-6 overflow-x-auto">
        <h3 className="text-xs font-semibold uppercase tracking-wider text-zinc-400 mb-3">
          Recent Requests
        </h3>
        <table className="w-full text-left text-xs border-collapse">
          <thead>
            <tr className="text-zinc-500 border-b border-zinc-800">
              <th className="py-2 pr-4">Model</th>
              <th className="py-2 pr-4">Prompt</th>
              <th className="py-2 pr-4">In / Out</th>
              <th className="py-2 pr-4">Speed</th>
              <th className="py-2">Latency</th>
            </tr>
          </thead>
          <tbody>
            {(usage.recent_logs || []).map((l) => (
              <tr key={l.id} className="border-b border-zinc-800/50">
                <td className="py-2 pr-4 font-mono text-zinc-300">{l.model_name || '-'}</td>
                <td className="py-2 pr-4 text-zinc-400 max-w-xs truncate">{l.transcript}</td>
                <td className="py-2 pr-4 text-zinc-300">{l.prompt_tokens || 0} / {l.completion_tokens || 0}</td>
                <td className="py-2 pr-4 text-amber-300">{l.tokens_per_sec || 0} tok/s</td>
                <td className="py-2 text-zinc-400">{l.latency_ms} ms</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}

export default memo(UsageDashboard)
