import React, { useState, memo } from 'react'
import { Plus, Trash2, Bookmark, Pin } from 'lucide-react'

function MemoryManager({ memories, onRefresh }) {
  const [content, setContent] = useState('')
  const [category, setCategory] = useState('general')
  const [pinned, setPinned] = useState(false)

  const handleAdd = async (e) => {
    e.preventDefault()
    if (!content.trim()) return
    await fetch('/api/memories', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ content: content.trim(), category, pinned: pinned || category === 'preference' }),
    })
    setContent('')
    setPinned(false)
    onRefresh()
  }

  const togglePin = async (m) => {
    await fetch(`/api/memories/${m.id}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ pinned: !m.pinned }),
    })
    onRefresh()
  }

  const handleDelete = async (id) => {
    await fetch(`/api/memories/${id}`, { method: 'DELETE' })
    onRefresh()
  }

  return (
    <div className="space-y-6">
      <div className="bg-zinc-900/70 border border-zinc-800 rounded-2xl p-6">
        <h2 className="text-sm font-semibold uppercase tracking-wider text-zinc-400 mb-4">Add Memory Manually</h2>
        <form onSubmit={handleAdd} className="space-y-3 text-sm">
          <div className="flex flex-wrap gap-3">
            <input
              required
              value={content}
              onChange={(e) => setContent(e.target.value)}
              placeholder="e.g. Exam on Tuesday"
              className="flex-1 min-w-[220px] bg-zinc-950 border border-zinc-800 rounded-xl px-4 py-2.5"
            />
            <select
              value={category}
              onChange={(e) => {
                const c = e.target.value
                setCategory(c)
                if (c === 'preference') setPinned(true)
              }}
              className="bg-zinc-950 border border-zinc-800 rounded-xl px-3 py-2.5"
            >
              <option value="general">General</option>
              <option value="preference">Preference (Always On)</option>
              <option value="exam">Exam</option>
              <option value="reminder">Reminder</option>
            </select>
            <button type="submit" className="px-4 py-2.5 rounded-xl bg-cyan-600 hover:bg-cyan-500 text-xs font-medium flex items-center gap-1.5">
              <Plus className="w-4 h-4" /> Save
            </button>
          </div>
          <label className="inline-flex items-center gap-2 text-xs text-zinc-400 cursor-pointer">
            <input type="checkbox" checked={pinned || category === 'preference'} onChange={(e) => setPinned(e.target.checked)} className="accent-cyan-500" />
            Always include in every prompt (pinned)
          </label>
        </form>
      </div>

      <div className="bg-zinc-900/70 border border-zinc-800 rounded-2xl p-6">
        <h2 className="text-sm font-semibold uppercase tracking-wider text-zinc-400 mb-4">Saved Memories ({memories.length})</h2>
        <div className="space-y-2">
          {memories.map((m) => {
            const isAlwaysOn = Boolean(m.pinned || m.category === 'preference')
            return (
              <div key={m.id} className="flex items-center justify-between p-3.5 rounded-xl bg-zinc-950 border border-zinc-800 text-sm">
                <div className="flex items-center gap-3">
                  <Bookmark className={`w-4 h-4 shrink-0 ${isAlwaysOn ? 'text-amber-400' : 'text-violet-400'}`} />
                  <div>
                    <div className="text-zinc-100">{m.content}</div>
                    <div className="flex items-center gap-2 mt-0.5 text-[11px] uppercase">
                      <span className="text-zinc-500">{m.category || 'general'}</span>
                      {isAlwaysOn && <span className="px-1.5 py-0.5 rounded bg-amber-500/15 text-amber-300">Always On</span>}
                    </div>
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <button onClick={() => togglePin(m)} className={`p-2 rounded-lg ${isAlwaysOn ? 'bg-amber-500/20 text-amber-300' : 'bg-zinc-800 text-zinc-400'}`}>
                    <Pin className="w-4 h-4" />
                  </button>
                  <button onClick={() => handleDelete(m.id)} className="p-2 rounded-lg bg-zinc-800 hover:bg-rose-900/60 text-rose-400">
                    <Trash2 className="w-4 h-4" />
                  </button>
                </div>
              </div>
            )
          })}
        </div>
      </div>
    </div>
  )
}

export default memo(MemoryManager)
