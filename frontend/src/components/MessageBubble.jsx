export function MessageBubble({ qaPair }) {
  return (
    <article className="space-y-2.5 rounded-2xl border border-slate-200 bg-white p-4 shadow-xs">
      <div><span className="text-[11px] font-semibold uppercase tracking-wide text-indigo-600">Question</span><p className="mt-0.5 text-sm font-medium text-slate-900">{qaPair.question}</p></div>
      <div className="border-t border-slate-100 pt-3"><span className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">Answer</span><p className="mt-1 whitespace-pre-wrap text-sm leading-relaxed text-slate-700">{qaPair.answer}</p></div>
    </article>
  )
}
