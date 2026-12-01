import React, { useState, useEffect } from 'react';
import { api } from '../api';
import {
  Award,
  Clock,
  AlertCircle,
  TrendingUp,
  Printer,
  ShieldCheck,
  HeartHandshake,
} from 'lucide-react';

export default function VolunteerGrowthImpactTab({ mode = 'growth' }) {
  const [growth, setGrowth] = useState(null);
  const [impact, setImpact] = useState(null);
  const [summaryModal, setSummaryModal] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    let active = true;
    async function load() {
      try {
        setLoading(true);
        setError('');
        if (mode === 'growth') {
          const g = await api.getVolunteerGrowth();
          if (active) setGrowth(g);
        } else {
          const imp = await api.getVolunteerImpact();
          if (active) setImpact(imp);
        }
      } catch (err) {
        if (active) setError(err.message || 'Failed to load data.');
      } finally {
        if (active) setLoading(false);
      }
    }
    load();
    return () => {
      active = false;
    };
  }, [mode]);

  const handleOpenPrintable = async () => {
    try {
      const s = await api.getVolunteerContributionSummary();
      setSummaryModal(s);
    } catch (err) {
      setError(err.message);
    }
  };

  if (loading) {
    return (
      <div className="p-10 text-center text-sm text-slate-500 bg-white rounded-2xl border border-slate-200">
        Loading {mode === 'growth' ? 'verified growth & achievements' : 'community impact'}...
      </div>
    );
  }

  if (error) {
    return (
      <div className="p-4 rounded-xl bg-red-50 border border-red-200 text-red-700 text-sm flex items-center gap-2">
        <AlertCircle className="w-4 h-4 shrink-0" /> {error}
      </div>
    );
  }

  if (mode === 'growth' && growth) {
    const pctMissions = growth.next_level
      ? Math.min(100, Math.round((growth.stats.total_completed_missions / growth.next_missions_req) * 100))
      : 100;

    return (
      <div className="space-y-6">
        {/* System Level vs Self-Reported + Printable Summary */}
        <div className="bg-white rounded-2xl border border-slate-200 p-6 flex flex-col lg:flex-row lg:items-center justify-between gap-4">
          <div className="space-y-1">
            <div className="flex flex-wrap items-center gap-2">
              <span className="px-3 py-1 rounded-full bg-teal-50 text-[#0F9D8A] border border-teal-200 text-xs font-extrabold">
                System-Derived Level: {growth.system_experience_level}
              </span>
              <span className="px-2.5 py-0.5 rounded-full bg-slate-100 text-slate-600 text-xs font-semibold capitalize">
                Self-Reported: {growth.self_reported_experience_level}
              </span>
            </div>
            <p className="text-xs text-slate-500 pt-1">{growth.level_note}</p>
            {growth.next_level && (
              <div className="pt-2 max-w-md">
                <div className="flex justify-between text-[11px] font-bold text-slate-600 mb-1">
                  <span>Progress to {growth.next_level}</span>
                  <span>
                    {growth.stats.total_completed_missions}/{growth.next_missions_req} missions •{' '}
                    {growth.stats.total_verified_hours}/{growth.next_hours_req} hrs
                  </span>
                </div>
                <div className="w-full bg-slate-100 h-2 rounded-full overflow-hidden">
                  <div className="h-full bg-[#0F9D8A] rounded-full" style={{ width: `${pctMissions}%` }} />
                </div>
              </div>
            )}
          </div>

          <button
            onClick={handleOpenPrintable}
            className="px-4 py-2.5 rounded-xl bg-[#0F2744] hover:bg-[#0A1B30] text-white text-xs font-bold flex items-center gap-2 self-start lg:self-auto"
          >
            <Printer className="w-4 h-4 text-[#0F9D8A]" /> Printable Contribution Summary
          </button>
        </div>

        {/* KPI Cards */}
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
          {[
            { label: 'Verified Missions', val: growth.stats.total_completed_missions },
            { label: 'Verified Hours', val: growth.stats.total_verified_hours },
            { label: 'Organisations Served', val: growth.stats.organisations_served },
            { label: 'Verified Tasks', val: growth.stats.total_verified_tasks },
            { label: 'Trainings Done', val: growth.stats.completed_training_modules },
            {
              label: 'Reliability',
              val:
                growth.reliability?.reliability_score !== null && growth.reliability?.reliability_score !== undefined
                  ? `${growth.reliability.reliability_score}/100`
                  : 'Not Yet Est.',
            },
          ].map((c) => (
            <div key={c.label} className="bg-white p-4 rounded-2xl border border-slate-200">
              <div className="text-[11px] font-bold text-slate-500 uppercase">{c.label}</div>
              <div className="text-xl font-black text-[#0F2744] mt-1">{c.val}</div>
            </div>
          ))}
        </div>

        {/* Achievements */}
        <div className="bg-white rounded-2xl border border-slate-200 p-5 space-y-3">
          <h3 className="text-base font-extrabold text-[#0F2744] flex items-center gap-2">
            <Award className="w-4 h-4 text-[#F28C28]" /> Achievements ({growth.achievements.length})
          </h3>
          {growth.achievements.length === 0 ? (
            <div className="text-xs text-slate-400 italic">Complete your first verified mission to unlock achievements!</div>
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
              {growth.achievements.map((a) => (
                <div key={a.id} className="p-4 rounded-xl bg-amber-50/50 border border-amber-200 text-xs space-y-1">
                  <div className="font-extrabold text-[#0F2744] flex items-center gap-1.5">
                    <Award className="w-4 h-4 text-[#F28C28]" /> {a.title}
                  </div>
                  <p className="text-slate-600">{a.description}</p>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Skill Development (Self-Reported vs Verified Evidence) */}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <div className="bg-white rounded-2xl border border-slate-200 p-5 space-y-3">
            <h3 className="text-sm font-extrabold text-[#0F2744] flex items-center gap-2">
              <ShieldCheck className="w-4 h-4 text-[#0F9D8A]" /> Skill Development &amp; Evidence
            </h3>
            <div className="text-xs">
              <span className="font-bold text-slate-500 block mb-1">Self-Reported Skills:</span>
              <div className="flex flex-wrap gap-1.5">
                {growth.skills_development.self_reported.map((sk) => (
                  <span key={sk} className="px-2.5 py-0.5 rounded-full bg-slate-100 text-slate-700 font-semibold">
                    {sk}
                  </span>
                ))}
              </div>
            </div>
            <div className="text-xs pt-2 border-t border-slate-100">
              <span className="font-bold text-emerald-800 block mb-1.5">System &amp; Organisation Verified Evidence:</span>
              {growth.skills_development.verified_evidence.length === 0 ? (
                <span className="text-slate-400 italic">No verified skill evidence yet.</span>
              ) : (
                <div className="space-y-1.5">
                  {growth.skills_development.verified_evidence.map((ev) => (
                    <div key={ev.id} className="flex items-center justify-between p-2 rounded-lg bg-emerald-50/50 border border-emerald-100">
                      <span className="font-bold text-[#0F2744]">{ev.skill_name}</span>
                      <span className="px-2 py-0.5 rounded-full bg-white border border-emerald-200 text-[10px] font-bold text-emerald-800 capitalize">
                        {ev.evidence_source.replace('_', ' ')}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>

          {/* Verified Experience History */}
          <div className="bg-white rounded-2xl border border-slate-200 p-5 space-y-3">
            <h3 className="text-sm font-extrabold text-[#0F2744] flex items-center gap-2">
              <Clock className="w-4 h-4 text-[#0F9D8A]" /> Verified Experience History ({growth.verified_experiences.length})
            </h3>
            {growth.verified_experiences.length === 0 ? (
              <div className="text-xs text-slate-400 italic">No verified mission experiences recorded yet.</div>
            ) : (
              <div className="space-y-2.5">
                {growth.verified_experiences.map((e) => (
                  <div key={e.id} className="p-3.5 rounded-xl bg-slate-50 border border-slate-200 text-xs space-y-1">
                    <div className="flex items-center justify-between">
                      <span className="font-bold text-[#0F2744]">{e.role_name} — {e.mission_title}</span>
                      <span className="font-bold text-[#0F9D8A]">{e.verified_hours} hrs</span>
                    </div>
                    <div className="text-slate-500">
                      {e.org_name} • {e.mission_completion_date} • {e.verified_tasks_count} verified task(s)
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>

        {/* Printable Summary Modal */}
        {summaryModal && (
          <div className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-xs flex items-center justify-center p-4 overflow-y-auto">
            <div className="bg-white rounded-2xl border border-slate-200 max-w-2xl w-full p-6 sm:p-8 shadow-2xl space-y-4">
              <div className="flex items-start justify-between border-b border-slate-200 pb-3">
                <div>
                  <h3 className="text-xl font-black text-[#0F2744]">SevaPath Contribution Summary</h3>
                  <p className="text-[11px] font-bold text-[#F28C28]">{summaryModal.record_label}</p>
                </div>
                <div className="flex gap-2 print:hidden">
                  <button
                    onClick={() => window.print()}
                    className="px-3 py-1.5 rounded-lg bg-[#0F9D8A] text-white text-xs font-bold flex items-center gap-1"
                  >
                    <Printer className="w-3.5 h-3.5" /> Print
                  </button>
                  <button
                    onClick={() => setSummaryModal(null)}
                    className="px-3 py-1.5 rounded-lg border border-slate-200 text-xs font-bold text-slate-600"
                  >
                    Close
                  </button>
                </div>
              </div>

              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs bg-slate-50 p-4 rounded-xl">
                <div><span className="text-slate-400 block">Volunteer</span><strong>{summaryModal.volunteer_name}</strong></div>
                <div><span className="text-slate-400 block">Level</span><strong>{summaryModal.system_experience_level}</strong></div>
                <div><span className="text-slate-400 block">Verified Missions</span><strong>{summaryModal.completed_missions}</strong></div>
                <div><span className="text-slate-400 block">Verified Hours</span><strong>{summaryModal.verified_hours} hrs</strong></div>
              </div>

              <div className="text-xs space-y-1">
                <strong>Verified Skills:</strong>{' '}
                {summaryModal.verified_skills.length > 0 ? summaryModal.verified_skills.join(', ') : 'None recorded yet'}
              </div>
              <div className="text-xs space-y-1">
                <strong>Achievements:</strong>{' '}
                {summaryModal.achievements.length > 0 ? summaryModal.achievements.map((a) => a.title).join(', ') : 'None yet'}
              </div>
              <div className="text-[11px] text-slate-400 pt-2 border-t border-slate-100">
                Generated on {new Date(summaryModal.generated_at).toLocaleString()}
              </div>
            </div>
          </div>
        )}
      </div>
    );
  }

  if (mode === 'impact' && impact) {
    const pc = impact.personal_contribution;
    return (
      <div className="space-y-6">
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
          <div className="bg-white p-5 rounded-2xl border border-slate-200">
            <div className="text-xs font-bold text-slate-500 uppercase">Personal Missions Completed</div>
            <div className="text-3xl font-black text-[#0F2744] mt-1">{pc.completed_missions}</div>
          </div>
          <div className="bg-white p-5 rounded-2xl border border-teal-200 bg-teal-50/30">
            <div className="text-xs font-bold text-[#0F9D8A] uppercase">Personal Verified Hours</div>
            <div className="text-3xl font-black text-[#0F2744] mt-1">{pc.verified_hours}</div>
          </div>
          <div className="bg-white p-5 rounded-2xl border border-slate-200">
            <div className="text-xs font-bold text-slate-500 uppercase">Verified Tasks Completed</div>
            <div className="text-3xl font-black text-[#0F2744] mt-1">{pc.verified_tasks_completed}</div>
          </div>
          <div className="bg-white p-5 rounded-2xl border border-slate-200">
            <div className="text-xs font-bold text-slate-500 uppercase">Causes Supported</div>
            <div className="text-sm font-bold text-[#0F2744] mt-2">
              {pc.causes_supported.length > 0 ? pc.causes_supported.join(', ') : 'None yet'}
            </div>
          </div>
        </div>

        <div className="bg-white rounded-2xl border border-slate-200 p-5 space-y-4">
          <h3 className="text-base font-extrabold text-[#0F2744] flex items-center gap-2">
            <TrendingUp className="w-4 h-4 text-[#0F9D8A]" /> Contribution Timeline
          </h3>
          {impact.contribution_timeline.length === 0 ? (
            <div className="text-xs text-slate-400 italic">Complete a mission with verified attendance to view your impact timeline.</div>
          ) : (
            <div className="space-y-3">
              {impact.contribution_timeline.map((item) => (
                <div key={item.mission_id} className="p-4 rounded-xl bg-slate-50 border border-slate-200 space-y-2 text-xs">
                  <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                    <div>
                      <span className="font-extrabold text-sm text-[#0F2744]">{item.mission_title}</span>
                      <div className="text-slate-500">{item.org_name} • Role: {item.role_name} • {item.completion_date}</div>
                    </div>
                    <div className="font-bold text-[#0F9D8A]">
                      Your Contribution: {item.personal_verified_hours} hrs • {item.personal_verified_tasks} task(s)
                    </div>
                  </div>
                  {item.mission_reported_outcome && (
                    <div className="p-3 rounded-lg bg-white border border-slate-200 text-slate-700">
                      <div className="font-bold text-[#0F2744] flex items-center gap-1.5">
                        <HeartHandshake className="w-3.5 h-3.5 text-[#F28C28]" />
                        Mission-Level Reported Outcome ({item.mission_reported_outcome.beneficiaries_reached} beneficiaries •{' '}
                        {item.mission_reported_outcome.service_units_delivered} {item.mission_reported_outcome.unit_type})
                      </div>
                      <p className="mt-1">{item.mission_reported_outcome.outcome_summary}</p>
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    );
  }

  return null;
}
