import React from 'react';

const FACTORS = [
  { key: 'skill_fit', label: 'Skills', max: 30, color: 'bg-emerald-500' },
  { key: 'location_fit', label: 'Location', max: 20, color: 'bg-blue-500' },
  { key: 'availability_fit', label: 'Availability', max: 20, color: 'bg-indigo-500' },
  { key: 'interest_fit', label: 'Cause Fit', max: 10, color: 'bg-teal-500' },
  { key: 'experience_fit', label: 'Experience', max: 10, color: 'bg-[#F28C28]' },
  { key: 'willingness_fit', label: 'Eagerness', max: 10, color: 'bg-purple-500' },
];

export default function MatchBreakdownBar({
  breakdown = {},
  totalScore = 0,
  reliability = null,
  verifiedEvidence = null,
  rankingScore = null,
}) {
  const relConf = reliability?.confidence;
  const relScore = reliability?.reliability_score;
  const relAdj = reliability?.reliability_adjustment || 0;
  const verMissions = verifiedEvidence?.verified_missions_count || 0;
  const verSkills = verifiedEvidence?.verified_skills || [];

  return (
    <div className="space-y-2.5 bg-slate-50 p-3 rounded-xl border border-slate-200">
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs font-semibold text-slate-700">
        <span>Match Breakdown</span>
        <div className="flex items-center gap-2">
          <span className="text-[#0F9D8A] font-bold">{totalScore} / 100 pts</span>
          {rankingScore !== null && rankingScore !== undefined && rankingScore !== totalScore && (
            <span className="px-2 py-0.5 rounded-full bg-indigo-50 text-indigo-800 border border-indigo-200 text-[10px] font-bold">
              Ranked: {rankingScore} ({relAdj >= 0 ? `+${relAdj}` : relAdj})
            </span>
          )}
        </div>
      </div>

      <div className="grid grid-cols-2 sm:grid-cols-3 gap-2 pt-1">
        {FACTORS.map((f) => {
          const val = Number(breakdown[f.key] || 0);
          const pct = Math.min(100, Math.round((val / f.max) * 100));

          return (
            <div key={f.key} className="bg-white p-2 rounded-lg border border-slate-100 shadow-2xs">
              <div className="flex justify-between items-center text-[11px] mb-1">
                <span className="text-slate-600 font-medium">{f.label}</span>
                <span className="font-semibold text-slate-900">{val}/{f.max}</span>
              </div>
              <div className="w-full bg-slate-100 h-1.5 rounded-full overflow-hidden">
                <div
                  className={`h-full rounded-full transition-all duration-500 ${f.color}`}
                  style={{ width: `${pct}%` }}
                />
              </div>
            </div>
          );
        })}
      </div>

      {(reliability || verifiedEvidence) && (
        <div className="flex flex-wrap items-center gap-2 pt-1 border-t border-slate-200/70 text-[11px] text-slate-600">
          {reliability && (
            <span className="px-2 py-0.5 rounded-full bg-white border border-slate-200 font-semibold">
              Reliability:{' '}
              {relScore !== null && relScore !== undefined
                ? `${relScore}/100 (${relConf?.replace('_', ' ')})`
                : 'Not yet established (Beginner-friendly eligible)'}
            </span>
          )}
          {verMissions > 0 && (
            <span className="px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-800 border border-emerald-200 font-semibold">
              Verified: {verMissions} mission(s){verSkills.length > 0 ? ` • ${verSkills.slice(0, 2).join(', ')}` : ''}
            </span>
          )}
        </div>
      )}
    </div>
  );
}
