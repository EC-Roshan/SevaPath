import React, { useState, useEffect } from 'react';
import { api } from '../api';
import {
  Star,
  CheckCircle2,
  AlertCircle,
  MessageSquare,
  ThumbsUp,
} from 'lucide-react';

const RATING_FIELDS = [
  { key: 'overall_rating', label: 'Overall Experience' },
  { key: 'coordination_rating', label: 'Organisation Coordination' },
  { key: 'communication_rating', label: 'Communication Quality' },
  { key: 'task_clarity_rating', label: 'Task Clarity' },
  { key: 'support_rating', label: 'Support & Guidance' },
  { key: 'learning_rating', label: 'Learning Experience' },
];

export default function VolunteerFeedbackTab() {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [successMsg, setSuccessMsg] = useState('');
  const [activeMission, setActiveMission] = useState(null);
  const [form, setForm] = useState({
    overall_rating: 5,
    coordination_rating: 5,
    communication_rating: 5,
    task_clarity_rating: 5,
    support_rating: 5,
    learning_rating: 5,
    written_feedback: '',
    would_volunteer_again: true,
  });

  const loadFeedback = async () => {
    try {
      setLoading(true);
      setError('');
      const res = await api.getVolunteerFeedback();
      setData(res);
    } catch (err) {
      setError(err.message || 'Failed to load feedback.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadFeedback();
  }, []);

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!activeMission) return;
    try {
      setError('');
      const res = await api.submitVolunteerFeedback(activeMission.mission_id, form);
      setSuccessMsg(res.message);
      setActiveMission(null);
      await loadFeedback();
    } catch (err) {
      setError(err.message);
    }
  };

  if (loading) {
    return (
      <div className="p-10 text-center text-sm text-slate-500 bg-white rounded-2xl border border-slate-200">
        Loading feedback records...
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

      {/* Pending Feedback Requests */}
      <div className="bg-white rounded-2xl border border-slate-200 p-5 space-y-4">
        <h3 className="text-base font-extrabold text-[#0F2744] flex items-center gap-2">
          <MessageSquare className="w-4 h-4 text-[#0F9D8A]" /> Pending Feedback Requests ({data?.pending_requests?.length || 0})
        </h3>
        {!data?.pending_requests?.length ? (
          <div className="text-xs text-slate-400 italic">No completed missions awaiting your feedback.</div>
        ) : (
          <div className="space-y-3">
            {data.pending_requests.map((req) => (
              <div key={req.mission_id} className="p-4 rounded-xl bg-teal-50/40 border border-teal-200 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                <div>
                  <div className="font-extrabold text-sm text-[#0F2744]">{req.mission_title}</div>
                  <div className="text-xs text-slate-600">{req.org_name} • Role: {req.role_name} • {req.mission_date}</div>
                </div>
                <button
                  onClick={() => setActiveMission(req)}
                  className="px-4 py-2 rounded-xl bg-[#0F9D8A] hover:bg-[#0C8575] text-white text-xs font-bold shrink-0"
                >
                  Give Feedback
                </button>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Feedback Form Modal / Inline Card */}
      {activeMission && (
        <form onSubmit={handleSubmit} className="bg-white rounded-2xl border-2 border-[#0F9D8A] p-6 space-y-4 shadow-md">
          <div className="flex items-center justify-between border-b border-slate-100 pb-3">
            <div>
              <h4 className="text-base font-extrabold text-[#0F2744]">Evaluate: {activeMission.mission_title}</h4>
              <p className="text-xs text-slate-500">Rate 1 (Poor) to 5 (Excellent)</p>
            </div>
            <button type="button" onClick={() => setActiveMission(null)} className="text-xs font-bold text-slate-500">
              Cancel
            </button>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4 text-xs">
            {RATING_FIELDS.map((rf) => (
              <div key={rf.key} className="p-3 rounded-xl bg-slate-50 border border-slate-200">
                <label className="block font-bold text-[#0F2744] mb-1.5">{rf.label}</label>
                <select
                  value={form[rf.key]}
                  onChange={(e) => setForm({ ...form, [rf.key]: Number(e.target.value) })}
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
            <label className="block font-bold text-slate-700 mb-1">Written Feedback (Optional, max 1500 chars)</label>
            <textarea
              rows={3}
              maxLength={1500}
              value={form.written_feedback}
              onChange={(e) => setForm({ ...form, written_feedback: e.target.value })}
              placeholder="Share what worked well and what could be improved..."
              className="w-full rounded-xl border border-slate-200 p-3 text-sm"
            />
          </div>

          <label className="flex items-center gap-2 text-xs font-semibold text-slate-700 cursor-pointer">
            <input
              type="checkbox"
              checked={form.would_volunteer_again}
              onChange={(e) => setForm({ ...form, would_volunteer_again: e.target.checked })}
            />
            <span>I would volunteer with this organisation again</span>
          </label>

          <div className="flex justify-end">
            <button type="submit" className="px-5 py-2.5 rounded-xl bg-[#0F2744] text-white text-xs font-bold">
              Submit Mission Feedback
            </button>
          </div>
        </form>
      )}

      {/* Strengths & Improvement Suggestions */}
      {(data?.strengths?.length > 0 || data?.improvement_suggestions?.length > 0) && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div className="bg-white rounded-2xl border border-emerald-200 p-5 space-y-2">
            <h4 className="text-sm font-extrabold text-emerald-800 flex items-center gap-1.5">
              <ThumbsUp className="w-4 h-4" /> Highlighted Strengths
            </h4>
            <div className="flex flex-wrap gap-1.5">
              {data.strengths.map((s) => (
                <span key={s} className="px-2.5 py-1 rounded-full bg-emerald-50 text-emerald-800 text-xs font-bold border border-emerald-200">
                  {s}
                </span>
              ))}
            </div>
          </div>
          <div className="bg-white rounded-2xl border border-orange-200 p-5 space-y-2">
            <h4 className="text-sm font-extrabold text-[#F28C28]">Growth &amp; Improvement Suggestions</h4>
            {data.improvement_suggestions.length === 0 ? (
              <p className="text-xs text-slate-500">Great evaluations so far—no critical improvement flags!</p>
            ) : (
              <ul className="list-disc pl-4 text-xs text-slate-700 space-y-1">
                {data.improvement_suggestions.map((imp) => <li key={imp}>{imp}</li>)}
              </ul>
            )}
          </div>
        </div>
      )}

      {/* Feedback Received & Submitted */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-white rounded-2xl border border-slate-200 p-5 space-y-3">
          <h3 className="text-sm font-extrabold text-[#0F2744] flex items-center gap-2">
            <Star className="w-4 h-4 text-[#F28C28]" /> Feedback Received ({data?.received_feedback?.length || 0})
          </h3>
          {!data?.received_feedback?.length ? (
            <div className="text-xs text-slate-400 italic">No organisation evaluations received yet.</div>
          ) : (
            <div className="space-y-3">
              {data.received_feedback.map((f) => (
                <div key={f.id} className="p-4 rounded-xl bg-slate-50 border border-slate-200 text-xs space-y-1.5">
                  <div className="flex items-center justify-between">
                    <span className="font-bold text-[#0F2744]">{f.mission_title}</span>
                    <span className="px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800 font-bold">{f.overall_rating}/5</span>
                  </div>
                  <div className="text-slate-500">{f.org_name} • Punctuality: {f.punctuality_rating}/5 • Tasks: {f.task_completion_rating}/5 • Teamwork: {f.teamwork_rating}/5</div>
                  {f.constructive_feedback && <p className="text-slate-700 pt-1">{f.constructive_feedback}</p>}
                  {f.observed_skills?.length > 0 && (
                    <div className="flex flex-wrap gap-1 pt-1">
                      {f.observed_skills.map((sk) => (
                        <span key={sk} className="px-2 py-0.5 rounded bg-teal-50 text-[#0F9D8A] font-semibold">Observed: {sk}</span>
                      ))}
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="bg-white rounded-2xl border border-slate-200 p-5 space-y-3">
          <h3 className="text-sm font-extrabold text-[#0F2744]">Feedback You Submitted ({data?.submitted_feedback?.length || 0})</h3>
          {!data?.submitted_feedback?.length ? (
            <div className="text-xs text-slate-400 italic">You haven&apos;t submitted mission feedback yet.</div>
          ) : (
            <div className="space-y-3">
              {data.submitted_feedback.map((f) => (
                <div key={f.id} className="p-4 rounded-xl bg-slate-50 border border-slate-200 text-xs space-y-1">
                  <div className="flex items-center justify-between">
                    <span className="font-bold text-[#0F2744]">{f.mission_title}</span>
                    <span className="px-2 py-0.5 rounded-full bg-teal-50 text-[#0F9D8A] font-bold">{f.overall_rating}/5</span>
                  </div>
                  <div className="text-slate-500">{f.org_name} • {f.mission_date}</div>
                  {f.written_feedback && <p className="text-slate-700 pt-1">{f.written_feedback}</p>}
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
