import React, { useState, useEffect } from 'react';
import { api } from '../api';
import {
  Star,
  CheckCircle2,
  AlertCircle,
  BarChart3,
  FileText,
  Sparkles,
} from 'lucide-react';

const UNIT_TYPES = [
  'meals distributed',
  'learning sessions conducted',
  'kg waste collected',
  'animals assisted',
  'items distributed',
  'participants supported',
];

export default function OrganisationFeedbackImpactTab({ mode = 'feedback' }) {
  const [fbData, setFbData] = useState(null);
  const [impactData, setImpactData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [successMsg, setSuccessMsg] = useState('');

  // Evaluation form state
  const [evalTarget, setEvalTarget] = useState(null);
  const [evalForm, setEvalForm] = useState({
    overall_rating: 5,
    punctuality_rating: 5,
    task_completion_rating: 5,
    communication_rating: 5,
    teamwork_rating: 5,
    responsibility_rating: 5,
    learning_progress_rating: 5,
    observed_skills: [],
    constructive_feedback: '',
    recommended_for_future: true,
  });

  // Impact report modal state
  const [reportTarget, setReportTarget] = useState(null);
  const [isEditingReport, setIsEditingReport] = useState(false);
  const [reportForm, setReportForm] = useState({
    objective: '',
    outcome_summary: '',
    beneficiaries_reached: 0,
    service_units_delivered: 0,
    unit_type: 'meals distributed',
    challenges_encountered: '',
    lessons_learned: '',
    future_recommendations: '',
    generate_ai_summary: true,
  });
  const [dateFilter, setDateFilter] = useState({ start_date: '', end_date: '' });

  const loadData = async () => {
    try {
      setLoading(true);
      setError('');
      if (mode === 'feedback') {
        const res = await api.getOrgFeedback();
        setFbData(res);
      } else {
        const res = await api.getOrgImpact(dateFilter.start_date, dateFilter.end_date);
        setImpactData(res);
      }
    } catch (err) {
      setError(err.message || 'Failed to load data.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, [mode]);

  const handleSubmitEvaluation = async (e) => {
    e.preventDefault();
    if (!evalTarget) return;
    try {
      setError('');
      const res = await api.submitOrgFeedback(evalTarget.mission_id, {
        ...evalForm,
        volunteer_id: evalTarget.volunteer_id,
      });
      setSuccessMsg(res.message);
      setEvalTarget(null);
      await loadData();
    } catch (err) {
      setError(err.message);
    }
  };

  const handleOpenImpactModal = (mission) => {
    setReportTarget(mission);
    if (mission.impact_report) {
      setIsEditingReport(true);
      setReportForm({
        objective: mission.impact_report.objective || '',
        outcome_summary: mission.impact_report.outcome_summary || '',
        beneficiaries_reached: mission.impact_report.beneficiaries_reached || 0,
        service_units_delivered: mission.impact_report.service_units_delivered || 0,
        unit_type: mission.impact_report.unit_type || 'participants supported',
        challenges_encountered: mission.impact_report.challenges_encountered || '',
        lessons_learned: mission.impact_report.lessons_learned || '',
        future_recommendations: mission.impact_report.future_recommendations || '',
        generate_ai_summary: false,
      });
    } else {
      setIsEditingReport(false);
      setReportForm({
        objective: `Deliver ${mission.cause} support via ${mission.title}`,
        outcome_summary: '',
        beneficiaries_reached: 0,
        service_units_delivered: 0,
        unit_type: 'meals distributed',
        challenges_encountered: '',
        lessons_learned: '',
        future_recommendations: '',
        generate_ai_summary: true,
      });
    }
  };

  const handleSubmitImpactReport = async (e) => {
    e.preventDefault();
    if (!reportTarget) return;
    try {
      setError('');
      if (isEditingReport) {
        await api.updateImpactReport(reportTarget.mission_id, reportForm);
        setSuccessMsg(`Impact report updated for "${reportTarget.title}".`);
      } else {
        await api.createImpactReport(reportTarget.mission_id, reportForm);
        setSuccessMsg(`Impact report submitted for "${reportTarget.title}".`);
      }
      setReportTarget(null);
      await loadData();
    } catch (err) {
      setError(err.message);
    }
  };

  if (loading) {
    return (
      <div className="p-10 text-center text-sm text-slate-500 bg-white rounded-2xl border border-slate-200">
        Loading {mode === 'feedback' ? 'evaluations & feedback' : 'impact analytics'}...
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {error && (
        <div className="p-4 rounded-xl bg-red-50 border border-red-200 text-red-700 text-sm flex items-center gap-2">
          <AlertCircle className="w-4 h-4 shrink-0" /> {error}
        </div>
      )}
      {successMsg && (
        <div className="p-4 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-800 text-sm flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 shrink-0" /> {successMsg}
        </div>
      )}

      {mode === 'feedback' && fbData && (
        <>
          {/* Summary Stats */}
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <div className="bg-white p-5 rounded-2xl border border-slate-200">
              <div className="text-xs font-bold text-slate-500 uppercase">Pending Volunteer Evaluations</div>
              <div className="text-3xl font-black text-[#0F2744] mt-1">{fbData.pending_evaluations.length}</div>
            </div>
            <div className="bg-white p-5 rounded-2xl border border-slate-200">
              <div className="text-xs font-bold text-slate-500 uppercase">Completed Evaluations</div>
              <div className="text-3xl font-black text-[#0F9D8A] mt-1">{fbData.completed_evaluations.length}</div>
            </div>
            <div className="bg-white p-5 rounded-2xl border border-slate-200">
              <div className="text-xs font-bold text-slate-500 uppercase">Avg Volunteer Experience Rating</div>
              <div className="text-3xl font-black text-[#F28C28] mt-1">
                {fbData.avg_volunteer_experience_rating !== null ? `${fbData.avg_volunteer_experience_rating}/5` : 'N/A'}
              </div>
            </div>
          </div>

          {/* Pending Evaluations */}
          <div className="bg-white rounded-2xl border border-slate-200 p-5 space-y-3">
            <h3 className="text-base font-extrabold text-[#0F2744]">Pending Volunteer Evaluations</h3>
            {fbData.pending_evaluations.length === 0 ? (
              <div className="text-xs text-slate-400 italic">No pending volunteer evaluations for completed missions.</div>
            ) : (
              <div className="space-y-2.5">
                {fbData.pending_evaluations.map((pe) => (
                  <div key={`${pe.mission_id}-${pe.volunteer_id}`} className="p-4 rounded-xl bg-slate-50 border border-slate-200 flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs">
                    <div>
                      <div className="font-extrabold text-sm text-[#0F2744]">{pe.volunteer_name}</div>
                      <div className="text-slate-600">
                        {pe.mission_title} • Role: {pe.role_name} • Verified Duration: {pe.verified_duration_minutes} mins • Tasks Verified: {pe.verified_tasks}/{pe.total_tasks}
                      </div>
                    </div>
                    <button
                      onClick={() => {
                        setEvalTarget(pe);
                        setEvalForm({
                          ...evalForm,
                          observed_skills: pe.role_skills || [],
                          constructive_feedback: '',
                        });
                      }}
                      className="px-4 py-2 rounded-xl bg-[#0F9D8A] text-white font-bold shrink-0"
                    >
                      Evaluate Volunteer
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Evaluation Form */}
          {evalTarget && (
            <form onSubmit={handleSubmitEvaluation} className="bg-white rounded-2xl border-2 border-[#0F9D8A] p-6 space-y-4 shadow-md">
              <div className="flex items-center justify-between border-b border-slate-100 pb-3">
                <div>
                  <h4 className="text-base font-extrabold text-[#0F2744]">
                    Evaluate {evalTarget.volunteer_name} — {evalTarget.mission_title}
                  </h4>
                  <p className="text-xs text-slate-500">
                    Objective record: {evalTarget.verified_duration_minutes} mins verified, {evalTarget.verified_tasks}/{evalTarget.total_tasks} tasks verified.
                  </p>
                </div>
                <button type="button" onClick={() => setEvalTarget(null)} className="text-xs font-bold text-slate-500">
                  Cancel
                </button>
              </div>

              <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 text-xs">
                {[
                  ['overall_rating', 'Overall Performance'],
                  ['punctuality_rating', 'Punctuality'],
                  ['task_completion_rating', 'Task Completion'],
                  ['communication_rating', 'Communication'],
                  ['teamwork_rating', 'Teamwork'],
                  ['responsibility_rating', 'Responsibility'],
                ].map(([key, label]) => (
                  <div key={key} className="p-3 rounded-xl bg-slate-50 border border-slate-200">
                    <label className="block font-bold text-[#0F2744] mb-1">{label}</label>
                    <select
                      value={evalForm[key]}
                      onChange={(e) => setEvalForm({ ...evalForm, [key]: Number(e.target.value) })}
                      className="w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 font-bold"
                    >
                      {[5, 4, 3, 2, 1].map((n) => (
                        <option key={n} value={n}>{n} / 5</option>
                      ))}
                    </select>
                  </div>
                ))}
              </div>

              <div className="text-xs">
                <label className="block font-bold text-slate-700 mb-1">Observed &amp; Verified Skills (Comma-separated)</label>
                <input
                  type="text"
                  value={(evalForm.observed_skills || []).join(', ')}
                  onChange={(e) =>
                    setEvalForm({
                      ...evalForm,
                      observed_skills: e.target.value.split(',').map((s) => s.trim()).filter(Boolean),
                    })
                  }
                  className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                />
              </div>

              <div className="text-xs">
                <label className="block font-bold text-slate-700 mb-1">Constructive Feedback (Optional)</label>
                <textarea
                  rows={2}
                  maxLength={1500}
                  value={evalForm.constructive_feedback}
                  onChange={(e) => setEvalForm({ ...evalForm, constructive_feedback: e.target.value })}
                  className="w-full rounded-xl border border-slate-200 p-3 text-sm"
                />
              </div>

              <div className="flex justify-end">
                <button type="submit" className="px-5 py-2.5 rounded-xl bg-[#0F2744] text-white text-xs font-bold">
                  Submit Volunteer Evaluation
                </button>
              </div>
            </form>
          )}

          {/* Mission Feedback Summaries & Completed Evaluations */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <div className="bg-white rounded-2xl border border-slate-200 p-5 space-y-3">
              <h3 className="text-sm font-extrabold text-[#0F2744] flex items-center gap-2">
                <Star className="w-4 h-4 text-[#F28C28]" /> Completed Volunteer Evaluations ({fbData.completed_evaluations.length})
              </h3>
              {fbData.completed_evaluations.length === 0 ? (
                <div className="text-xs text-slate-400 italic">No volunteer evaluations submitted yet.</div>
              ) : (
                <div className="space-y-2.5">
                  {fbData.completed_evaluations.map((ce) => (
                    <div key={ce.id} className="p-3.5 rounded-xl bg-slate-50 border border-slate-200 text-xs">
                      <div className="flex justify-between font-bold text-[#0F2744]">
                        <span>{ce.volunteer_name} — {ce.mission_title}</span>
                        <span className="text-[#0F9D8A]">{ce.overall_rating}/5</span>
                      </div>
                      {ce.constructive_feedback && <p className="text-slate-600 mt-1">{ce.constructive_feedback}</p>}
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className="bg-white rounded-2xl border border-slate-200 p-5 space-y-3">
              <h3 className="text-sm font-extrabold text-[#0F2744]">Mission Feedback from Volunteers</h3>
              {fbData.mission_summaries.length === 0 ? (
                <div className="text-xs text-slate-400 italic">No completed missions yet.</div>
              ) : (
                <div className="space-y-2.5">
                  {fbData.mission_summaries.map((ms) => (
                    <div key={ms.mission_id} className="p-3.5 rounded-xl bg-slate-50 border border-slate-200 text-xs space-y-1">
                      <div className="flex justify-between font-bold text-[#0F2744]">
                        <span>{ms.mission_title}</span>
                        <span>{ms.avg_volunteer_experience_rating !== null ? `${ms.avg_volunteer_experience_rating}/5` : 'No ratings yet'}</span>
                      </div>
                      {ms.volunteer_comments.map((vc, idx) => (
                        <div key={idx} className="text-slate-600 pl-2 border-l-2 border-teal-200">
                          <strong>{vc.volunteer_name}</strong> ({vc.overall_rating}/5): {vc.written_feedback || 'No comment'}
                        </div>
                      ))}
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </>
      )}

      {mode === 'impact' && impactData && (
        <>
          {/* Date Filter */}
          <div className="bg-white rounded-2xl border border-slate-200 p-4 flex flex-wrap items-end gap-3 text-xs">
            <div>
              <label className="block font-bold text-slate-500 mb-1">From Date</label>
              <input
                type="date"
                value={dateFilter.start_date}
                onChange={(e) => setDateFilter({ ...dateFilter, start_date: e.target.value })}
                className="rounded-lg border border-slate-200 px-3 py-1.5"
              />
            </div>
            <div>
              <label className="block font-bold text-slate-500 mb-1">To Date</label>
              <input
                type="date"
                value={dateFilter.end_date}
                onChange={(e) => setDateFilter({ ...dateFilter, end_date: e.target.value })}
                className="rounded-lg border border-slate-200 px-3 py-1.5"
              />
            </div>
            <button onClick={loadData} className="px-4 py-2 rounded-xl bg-[#0F2744] text-white font-bold">
              Apply Filter
            </button>
          </div>

          {/* KPI Grid */}
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3">
            {[
              { label: 'Total Missions', val: impactData.kpis.total_missions_created },
              { label: 'Completed Missions', val: impactData.kpis.completed_missions },
              { label: 'Unique Verified Vols', val: impactData.kpis.unique_participating_volunteers },
              { label: 'Verified Hours', val: impactData.kpis.total_verified_volunteer_hours },
              {
                label: 'Reported Beneficiaries',
                val: impactData.kpis.reported_beneficiary_contacts,
              },
              {
                label: 'Completion Rate',
                val: impactData.kpis.mission_completion_rate !== null ? `${impactData.kpis.mission_completion_rate}%` : 'N/A',
              },
              {
                label: 'Attendance Rate',
                val: impactData.kpis.attendance_rate !== null ? `${impactData.kpis.attendance_rate}%` : 'N/A',
              },
              {
                label: 'Training Completion',
                val: impactData.kpis.training_completion_rate !== null ? `${impactData.kpis.training_completion_rate}%` : 'N/A',
              },
              {
                label: 'Backup Success Rate',
                val: impactData.kpis.backup_success_rate !== null ? `${impactData.kpis.backup_success_rate}%` : 'N/A',
              },
              {
                label: 'Avg Vol Rating',
                val: impactData.kpis.avg_volunteer_experience_rating !== null ? `${impactData.kpis.avg_volunteer_experience_rating}/5` : 'N/A',
              },
            ].map((k) => (
              <div key={k.label} className="bg-white p-4 rounded-2xl border border-slate-200">
                <div className="text-[11px] font-bold text-slate-500 uppercase">{k.label}</div>
                <div className="text-2xl font-black text-[#0F2744] mt-1">{k.val}</div>
              </div>
            ))}
          </div>

          {/* Cause-Specific Service Units */}
          {Object.keys(impactData.kpis.service_units_by_type || {}).length > 0 && (
            <div className="bg-white rounded-2xl border border-slate-200 p-5 space-y-2">
              <h3 className="text-sm font-extrabold text-[#0F2744] flex items-center gap-2">
                <BarChart3 className="w-4 h-4 text-[#0F9D8A]" /> Organisation-Reported Service Outcomes (By Unit)
              </h3>
              <div className="flex flex-wrap gap-3">
                {Object.entries(impactData.kpis.service_units_by_type).map(([unit, total]) => (
                  <div key={unit} className="px-4 py-2.5 rounded-xl bg-teal-50 border border-teal-200 text-xs">
                    <span className="font-black text-lg text-[#0F2744]">{total}</span>{' '}
                    <span className="font-semibold text-[#0F9D8A]">{unit}</span>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Mission-wise Impact Reports */}
          <div className="bg-white rounded-2xl border border-slate-200 p-5 space-y-3">
            <h3 className="text-base font-extrabold text-[#0F2744] flex items-center gap-2">
              <FileText className="w-4 h-4 text-[#0F9D8A]" /> Mission-wise Impact Reports
            </h3>
            {impactData.missions.length === 0 ? (
              <div className="text-xs text-slate-400 italic">No missions found in the selected range.</div>
            ) : (
              <div className="space-y-3">
                {impactData.missions.map((m) => (
                  <div key={m.mission_id} className="p-4 rounded-xl bg-slate-50 border border-slate-200 space-y-2 text-xs">
                    <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                      <div>
                        <span className="font-extrabold text-sm text-[#0F2744]">{m.title}</span>
                        <span className="ml-2 px-2 py-0.5 rounded-full bg-white border border-slate-200 capitalize font-semibold">
                          {m.status.replace('_', ' ')}
                        </span>
                        <div className="text-slate-500">{m.cause} • {m.date}</div>
                      </div>
                      {m.status === 'completed' && (
                        <button
                          onClick={() => handleOpenImpactModal(m)}
                          className="px-3.5 py-2 rounded-xl bg-[#0F9D8A] text-white font-bold shrink-0"
                        >
                          {m.impact_report ? 'Edit Impact Report' : 'Submit Impact Report'}
                        </button>
                      )}
                    </div>
                    {m.impact_report && (
                      <div className="p-3 rounded-lg bg-white border border-slate-200 space-y-1">
                        <div className="font-bold text-[#0F2744]">
                          Reported: {m.impact_report.beneficiaries_reached} beneficiaries •{' '}
                          {m.impact_report.service_units_delivered} {m.impact_report.unit_type} | Verified:{' '}
                          {m.impact_report.verified_volunteers_count} volunteers ({m.impact_report.verified_hours_total} hrs)
                        </div>
                        <p className="text-slate-600">{m.impact_report.outcome_summary}</p>
                        {m.impact_report.ai_narrative_summary && (
                          <div className="p-2 rounded bg-teal-50/50 border border-teal-100 text-slate-700 mt-1">
                            <span className="font-bold text-[#0F9D8A] flex items-center gap-1">
                              <Sparkles className="w-3 h-3" /> Summary ({m.impact_report.ai_narrative_source}):
                            </span>
                            {m.impact_report.ai_narrative_summary}
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Impact Report Modal */}
          {reportTarget && (
            <div className="fixed inset-0 z-50 bg-slate-900/50 backdrop-blur-xs flex items-center justify-center p-4 overflow-y-auto">
              <form
                onSubmit={handleSubmitImpactReport}
                className="bg-white rounded-2xl border border-slate-200 max-w-xl w-full p-6 shadow-2xl space-y-3 text-xs"
              >
                <div className="flex justify-between items-center border-b border-slate-100 pb-2">
                  <h4 className="text-base font-extrabold text-[#0F2744]">
                    {isEditingReport ? 'Edit' : 'Submit'} Impact Report: {reportTarget.title}
                  </h4>
                  <button type="button" onClick={() => setReportTarget(null)} className="font-bold text-slate-500">
                    Cancel
                  </button>
                </div>

                <div>
                  <label className="block font-bold text-slate-700 mb-1">Mission Objective *</label>
                  <input
                    type="text"
                    required
                    value={reportForm.objective}
                    onChange={(e) => setReportForm({ ...reportForm, objective: e.target.value })}
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label className="block font-bold text-slate-700 mb-1">Outcome Summary *</label>
                  <textarea
                    rows={2}
                    required
                    value={reportForm.outcome_summary}
                    onChange={(e) => setReportForm({ ...reportForm, outcome_summary: e.target.value })}
                    className="w-full rounded-xl border border-slate-200 p-2.5 text-sm"
                  />
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                  <div>
                    <label className="block font-bold text-slate-700 mb-1">Beneficiaries Reached</label>
                    <input
                      type="number"
                      min="0"
                      value={reportForm.beneficiaries_reached}
                      onChange={(e) => setReportForm({ ...reportForm, beneficiaries_reached: parseInt(e.target.value) || 0 })}
                      className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                    />
                  </div>
                  <div>
                    <label className="block font-bold text-slate-700 mb-1">Service Units</label>
                    <input
                      type="number"
                      min="0"
                      step="0.5"
                      value={reportForm.service_units_delivered}
                      onChange={(e) => setReportForm({ ...reportForm, service_units_delivered: parseFloat(e.target.value) || 0 })}
                      className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                    />
                  </div>
                  <div>
                    <label className="block font-bold text-slate-700 mb-1">Unit Type</label>
                    <select
                      value={reportForm.unit_type}
                      onChange={(e) => setReportForm({ ...reportForm, unit_type: e.target.value })}
                      className="w-full rounded-xl border border-slate-200 px-2.5 py-2 text-sm"
                    >
                      {UNIT_TYPES.map((u) => (
                        <option key={u} value={u}>{u}</option>
                      ))}
                    </select>
                  </div>
                </div>

                <div>
                  <label className="block font-bold text-slate-700 mb-1">Challenges &amp; Lessons Learned (Optional)</label>
                  <input
                    type="text"
                    value={reportForm.lessons_learned}
                    onChange={(e) => setReportForm({ ...reportForm, lessons_learned: e.target.value })}
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                  />
                </div>

                <label className="flex items-center gap-2 font-semibold text-slate-700 cursor-pointer pt-1">
                  <input
                    type="checkbox"
                    checked={reportForm.generate_ai_summary}
                    onChange={(e) => setReportForm({ ...reportForm, generate_ai_summary: e.target.checked })}
                  />
                  <span>Generate concise AI / deterministic impact narrative summary</span>
                </label>

                <div className="flex justify-end pt-2">
                  <button type="submit" className="px-5 py-2.5 rounded-xl bg-[#0F2744] text-white font-bold">
                    {isEditingReport ? 'Save Impact Report' : 'Submit Impact Report'}
                  </button>
                </div>
              </form>
            </div>
          )}
        </>
      )}
    </div>
  );
}
