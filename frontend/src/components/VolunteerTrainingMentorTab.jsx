import React, { useState, useEffect } from 'react';
import { api } from '../api';
import {
  BookOpen,
  CheckCircle2,
  AlertCircle,
  Award,
  Clock,
  ShieldCheck,
} from 'lucide-react';

export default function VolunteerTrainingMentorTab({ mode = 'training' }) {
  const [trainings, setTrainings] = useState([]);
  const [mentoring, setMentoring] = useState({ as_beginner: [], as_mentor: [] });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [successMsg, setSuccessMsg] = useState('');
  const [quizAnswers, setQuizAnswers] = useState({});
  const [guidanceDrafts, setGuidanceDrafts] = useState({});

  const loadData = async () => {
    try {
      setLoading(true);
      setError('');
      const [tData, mData] = await Promise.all([
        api.getMyTrainingCentre(),
        api.getMyMentoring(),
      ]);
      setTrainings(tData);
      setMentoring(mData);
    } catch (err) {
      setError(err.message || 'Failed to load training & mentoring data.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const handleToggleStep = async (item, stepIdx) => {
    const current = item.completed_steps || [];
    const next = current.includes(stepIdx)
      ? current.filter((i) => i !== stepIdx)
      : [...current, stepIdx];
    try {
      setError('');
      await api.updateMyTrainingProgress(item.assignment_id, {
        status: item.status === 'completed' ? 'completed' : 'in_progress',
        completed_steps: next,
      });
      await loadData();
    } catch (err) {
      setError(err.message);
    }
  };

  const handleCompleteTraining = async (item) => {
    const answers = (item.knowledge_check || []).map(
      (_, idx) => quizAnswers[`${item.assignment_id}-${idx}`] ?? 0
    );
    try {
      setError('');
      const res = await api.updateMyTrainingProgress(item.assignment_id, {
        status: 'completed',
        completed_steps: item.checklist_steps?.map((_, i) => i) || [],
        quiz_answers: answers,
      });
      setSuccessMsg(res.message);
      await loadData();
    } catch (err) {
      setError(err.message);
    }
  };

  const handleMentorComplete = async (sessionId) => {
    try {
      setError('');
      const res = await api.updateMentoringSession(sessionId, {
        status: 'completed',
        guidance_notes: guidanceDrafts[sessionId] || 'Preparation guidance completed.',
      });
      setSuccessMsg(res.message);
      await loadData();
    } catch (err) {
      setError(err.message);
    }
  };

  const handleBeginnerConfirm = async (sessionId) => {
    try {
      setError('');
      const res = await api.updateMentoringSession(sessionId, {
        beginner_confirmed: true,
      });
      setSuccessMsg(res.message);
      await loadData();
    } catch (err) {
      setError(err.message);
    }
  };

  if (loading) {
    return (
      <div className="p-10 text-center text-sm text-slate-500 bg-white rounded-2xl border border-slate-200">
        Loading {mode === 'training' ? 'Training Centre' : 'Mentoring Portal'}...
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

      {mode === 'training' && (
        <div className="space-y-4">
          {trainings.length === 0 ? (
            <div className="p-10 text-center text-sm text-slate-500 bg-white rounded-2xl border border-slate-200">
              No training modules assigned to you yet.
            </div>
          ) : (
            trainings.map((t) => (
              <div key={t.assignment_id} className="bg-white rounded-2xl border border-slate-200 p-6 shadow-2xs space-y-4">
                <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-3 border-b border-slate-100 pb-4">
                  <div>
                    <div className="flex flex-wrap items-center gap-2 mb-1">
                      <span className={`px-2.5 py-0.5 rounded-full text-[11px] font-bold ${
                        t.is_required ? 'bg-orange-100 text-[#F28C28]' : 'bg-slate-100 text-slate-600'
                      }`}>
                        {t.is_required ? 'Required' : 'Optional'}
                      </span>
                      <span className="text-xs text-slate-500 flex items-center gap-1">
                        <Clock className="w-3.5 h-3.5" /> {t.estimated_minutes} mins
                      </span>
                      <span className="text-xs text-[#0F9D8A] font-semibold">
                        {t.mission_title} • {t.role_name}
                      </span>
                    </div>
                    <h3 className="text-lg font-extrabold text-[#0F2744] flex items-center gap-2">
                      <BookOpen className="w-4 h-4 text-[#0F9D8A]" /> {t.title}
                    </h3>
                    <p className="text-xs text-slate-600 mt-1">{t.description}</p>
                  </div>

                  <div className="flex flex-col items-end gap-1 shrink-0">
                    <span className={`px-3 py-1 rounded-full text-xs font-bold capitalize ${
                      t.status === 'completed'
                        ? 'bg-emerald-100 text-emerald-800'
                        : t.status === 'in_progress'
                        ? 'bg-sky-100 text-sky-800'
                        : 'bg-slate-100 text-slate-600'
                    }`}>
                      {t.status.replace('_', ' ')}
                    </span>
                    {t.org_verified && (
                      <span className="text-[11px] font-bold text-emerald-700 flex items-center gap-1">
                        <ShieldCheck className="w-3.5 h-3.5" /> Org Verified
                      </span>
                    )}
                  </div>
                </div>

                <div className="text-xs text-slate-700 bg-slate-50 p-4 rounded-xl border border-slate-100 space-y-2">
                  <div className="font-bold text-[#0F2744]">Instructions</div>
                  <p className="whitespace-pre-line">{t.instructions}</p>
                  {t.safety_guidelines && (
                    <div className="pt-2 border-t border-slate-200">
                      <span className="font-bold text-orange-800">Safety Guidelines:</span> {t.safety_guidelines}
                    </div>
                  )}
                </div>

                {t.checklist_steps && t.checklist_steps.length > 0 && (
                  <div className="space-y-2">
                    <div className="text-xs font-bold text-[#0F2744]">Preparation Checklist</div>
                    {t.checklist_steps.map((step, idx) => {
                      const checked = (t.completed_steps || []).includes(idx);
                      return (
                        <label key={idx} className="flex items-center gap-2 text-xs text-slate-700 cursor-pointer">
                          <input
                            type="checkbox"
                            checked={checked}
                            disabled={t.status === 'completed'}
                            onChange={() => handleToggleStep(t, idx)}
                            className="w-4 h-4 rounded text-[#0F9D8A]"
                          />
                          <span className={checked ? 'line-through text-slate-400' : ''}>{step}</span>
                        </label>
                      );
                    })}
                  </div>
                )}

                {t.knowledge_check && t.knowledge_check.length > 0 && t.status !== 'completed' && (
                  <div className="space-y-3 bg-teal-50/40 p-4 rounded-xl border border-teal-100">
                    <div className="text-xs font-bold text-[#0F2744]">Quick Knowledge Check</div>
                    {t.knowledge_check.map((q, qIdx) => (
                      <div key={qIdx} className="space-y-1.5 text-xs">
                        <div className="font-semibold text-slate-800">{qIdx + 1}. {q.question}</div>
                        <div className="space-y-1">
                          {(q.options || []).map((opt, oIdx) => (
                            <label key={oIdx} className="flex items-center gap-2 cursor-pointer">
                              <input
                                type="radio"
                                name={`quiz-${t.assignment_id}-${qIdx}`}
                                checked={(quizAnswers[`${t.assignment_id}-${qIdx}`] ?? 0) === oIdx}
                                onChange={() =>
                                  setQuizAnswers({ ...quizAnswers, [`${t.assignment_id}-${qIdx}`]: oIdx })
                                }
                              />
                              <span>{opt}</span>
                            </label>
                          ))}
                        </div>
                      </div>
                    ))}
                  </div>
                )}

                {t.status !== 'completed' && (
                  <div className="flex justify-end">
                    <button
                      onClick={() => handleCompleteTraining(t)}
                      className="px-4 py-2 rounded-xl bg-[#0F9D8A] hover:bg-[#0C8575] text-white text-xs font-bold flex items-center gap-1.5"
                    >
                      <CheckCircle2 className="w-4 h-4" /> Complete Training Module
                    </button>
                  </div>
                )}
              </div>
            ))
          )}
        </div>
      )}

      {mode === 'mentor' && (
        <div className="space-y-6">
          {/* As Beginner */}
          <div className="bg-white rounded-2xl border border-slate-200 p-6 space-y-4">
            <h3 className="text-base font-extrabold text-[#0F2744] flex items-center gap-2">
              <Award className="w-4 h-4 text-[#0F9D8A]" /> My Assigned Mentors
            </h3>
            {mentoring.as_beginner.length === 0 ? (
              <div className="text-xs text-slate-400 italic">No mentor assigned to you for upcoming missions.</div>
            ) : (
              <div className="space-y-3">
                {mentoring.as_beginner.map((s) => (
                  <div key={s.id} className="p-4 rounded-xl bg-slate-50 border border-slate-200 space-y-2 text-xs">
                    <div className="flex items-center justify-between">
                      <div>
                        <span className="font-extrabold text-sm text-[#0F2744]">{s.mentor_name}</span>{' '}
                        <span className="text-slate-500">({s.mentor_experience})</span>
                        <div className="text-slate-600 mt-0.5">{s.mission_title} • {s.role_name} ({s.mission_date})</div>
                      </div>
                      <span className="px-2.5 py-0.5 rounded-full bg-teal-50 text-[#0F9D8A] font-bold capitalize">
                        {s.status.replace('_', ' ')}
                      </span>
                    </div>
                    {s.guidance_notes && (
                      <div className="p-3 rounded-lg bg-white border border-slate-200 text-slate-700">
                        <strong>Mentor Guidance:</strong> {s.guidance_notes}
                      </div>
                    )}
                    {!s.beginner_confirmed && (
                      <button
                        onClick={() => handleBeginnerConfirm(s.id)}
                        className="px-3.5 py-1.5 rounded-lg bg-[#0F9D8A] text-white font-bold"
                      >
                        Confirm Readiness with Mentor
                      </button>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* As Mentor */}
          <div className="bg-white rounded-2xl border border-slate-200 p-6 space-y-4">
            <h3 className="text-base font-extrabold text-[#0F2744] flex items-center gap-2">
              <Award className="w-4 h-4 text-[#F28C28]" /> Beginners You Are Mentoring
            </h3>
            {mentoring.as_mentor.length === 0 ? (
              <div className="text-xs text-slate-400 italic">You are not currently assigned as a mentor for any beginners.</div>
            ) : (
              <div className="space-y-3">
                {mentoring.as_mentor.map((s) => (
                  <div key={s.id} className="p-4 rounded-xl bg-slate-50 border border-slate-200 space-y-3 text-xs">
                    <div className="flex items-center justify-between">
                      <div>
                        <span className="font-extrabold text-sm text-[#0F2744]">Beginner: {s.beginner_name}</span>
                        <div className="text-slate-600 mt-0.5">{s.mission_title} • {s.role_name} ({s.mission_date})</div>
                      </div>
                      <span className="px-2.5 py-0.5 rounded-full bg-orange-100 text-[#F28C28] font-bold capitalize">
                        {s.status.replace('_', ' ')}
                      </span>
                    </div>
                    {s.status !== 'completed' && (
                      <div className="space-y-2">
                        <textarea
                          rows={2}
                          placeholder="Share preparation guidance and arrival tips..."
                          value={guidanceDrafts[s.id] ?? s.guidance_notes}
                          onChange={(e) => setGuidanceDrafts({ ...guidanceDrafts, [s.id]: e.target.value })}
                          className="w-full rounded-xl border border-slate-200 p-2.5 text-xs bg-white"
                        />
                        <button
                          onClick={() => handleMentorComplete(s.id)}
                          className="px-4 py-1.5 rounded-lg bg-[#0F2744] text-white font-bold"
                        >
                          Save Guidance &amp; Mark Mentoring Completed
                        </button>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
