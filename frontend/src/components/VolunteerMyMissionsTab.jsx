import React, { useState, useEffect } from 'react';
import { api } from '../api';
import {
  Calendar,
  Clock,
  MapPin,
  CheckCircle2,
  XCircle,
  AlertCircle,
  Sparkles,
  BookOpen,
} from 'lucide-react';

export default function VolunteerMyMissionsTab({ onDataChanged }) {
  const [missions, setMissions] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [successMsg, setSuccessMsg] = useState('');
  const [filter, setFilter] = useState('all'); // all | awaiting | confirmed | standby | completed_cancelled
  const [cancelModal, setCancelModal] = useState(null);
  const [cancelReason, setCancelReason] = useState('');

  const loadMyMissions = async () => {
    try {
      setLoading(true);
      setError('');
      const data = await api.getMyMissions();
      setMissions(data);
    } catch (err) {
      setError(err.message || 'Failed to load your missions.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadMyMissions();
  }, []);

  const handleAccept = async (appId) => {
    try {
      setError('');
      const res = await api.acceptAssignment(appId);
      setSuccessMsg(res.message);
      await loadMyMissions();
      if (onDataChanged) onDataChanged();
    } catch (err) {
      setError(err.message);
    }
  };

  const handleDecline = async (appId) => {
    const reason = window.prompt('Optional reason for declining:') || 'Schedule conflict';
    try {
      setError('');
      const res = await api.declineAssignment(appId, reason);
      setSuccessMsg(res.message);
      await loadMyMissions();
      if (onDataChanged) onDataChanged();
    } catch (err) {
      setError(err.message);
    }
  };

  const handleCancelSubmit = async (e) => {
    e.preventDefault();
    if (!cancelModal) return;
    try {
      setError('');
      const res = await api.cancelAssignment(cancelModal.application_id, cancelReason || 'Cancelled by volunteer');
      setSuccessMsg(res.message);
      setCancelModal(null);
      setCancelReason('');
      await loadMyMissions();
      if (onDataChanged) onDataChanged();
    } catch (err) {
      setError(err.message);
    }
  };

  const handleChecklist = async (appId) => {
    try {
      setError('');
      const res = await api.completeChecklist(appId);
      setSuccessMsg(`${res.message} Readiness: ${res.readiness_status.replace('_', ' ')}.`);
      await loadMyMissions();
    } catch (err) {
      setError(err.message);
    }
  };

  const filtered = missions.filter((m) => {
    if (filter === 'awaiting') {
      return ['awaiting_confirmation', 'invited', 'selected_primary', 'selected_backup', 'replacement_offered'].includes(m.status) || m.needs_reconfirmation;
    }
    if (filter === 'confirmed') return m.status === 'confirmed' && !['completed', 'cancelled'].includes(m.mission_status);
    if (filter === 'standby') return m.status === 'standby';
    if (filter === 'completed_cancelled') return ['cancelled', 'declined'].includes(m.status) || ['completed', 'cancelled'].includes(m.mission_status);
    return true;
  });

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap gap-2">
        {[
          { id: 'all', label: `All (${missions.length})` },
          { id: 'awaiting', label: 'Action Needed / Invitations' },
          { id: 'confirmed', label: 'Confirmed Upcoming' },
          { id: 'standby', label: 'Standby / Backup' },
          { id: 'completed_cancelled', label: 'Completed / Cancelled' },
        ].map((f) => (
          <button
            key={f.id}
            onClick={() => setFilter(f.id)}
            className={`px-3 py-1.5 rounded-xl text-xs font-bold border transition-colors ${
              filter === f.id ? 'bg-[#0F2744] text-white border-[#0F2744]' : 'bg-white text-slate-600 border-slate-200'
            }`}
          >
            {f.label}
          </button>
        ))}
      </div>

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

      {loading ? (
        <div className="p-10 text-center text-sm text-slate-500 bg-white rounded-2xl border border-slate-200">
          Loading your mission assignments...
        </div>
      ) : filtered.length === 0 ? (
        <div className="p-10 text-center text-sm text-slate-500 bg-white rounded-2xl border border-slate-200">
          No missions in this category yet.
        </div>
      ) : (
        <div className="space-y-4">
          {filtered.map((m) => {
            const canAccept = ['awaiting_confirmation', 'invited', 'selected_primary', 'selected_backup', 'replacement_offered'].includes(m.status) || m.needs_reconfirmation;
            const canDecline = ['awaiting_confirmation', 'invited', 'selected_primary', 'selected_backup', 'replacement_offered'].includes(m.status);
            const canCancel = ['confirmed', 'standby'].includes(m.status) && !['completed', 'cancelled'].includes(m.mission_status);

            return (
              <div key={m.application_id} className="bg-white rounded-2xl border border-slate-200 p-5 sm:p-6 shadow-2xs space-y-4">
                <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-3">
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="px-2.5 py-0.5 rounded-full text-xs font-bold bg-teal-50 text-[#0F9D8A] border border-teal-200">
                        {m.cause}
                      </span>
                      <span className="px-2.5 py-0.5 rounded-full text-xs font-bold bg-slate-100 text-[#0F2744] capitalize">
                        {m.assignment_type} role
                      </span>
                      <span className="px-2.5 py-0.5 rounded-full text-xs font-bold bg-sky-50 text-sky-800 border border-sky-200 capitalize">
                        Mission: {m.mission_status.replace('_', ' ')}
                      </span>
                      {m.is_team_leader && (
                        <span className="px-2.5 py-0.5 rounded-full text-xs font-bold bg-[#F28C28] text-white">
                          Team Leader
                        </span>
                      )}
                    </div>
                    <h3 className="text-lg font-extrabold text-[#0F2744]">
                      {m.role_name} — {m.mission_title}
                    </h3>
                    <p className="text-xs text-slate-500">Organisation: <strong className="text-slate-700">{m.org_name}</strong></p>
                  </div>

                  <div className="flex flex-col items-start sm:items-end gap-1.5 shrink-0">
                    <span className={`px-3 py-1 rounded-full text-xs font-bold capitalize border ${
                      m.status === 'confirmed'
                        ? 'bg-emerald-100 text-emerald-800 border-emerald-200'
                        : m.status === 'replacement_offered'
                        ? 'bg-orange-100 text-[#F28C28] border-orange-300 animate-pulse'
                        : m.status === 'standby'
                        ? 'bg-amber-50 text-amber-800 border-amber-200'
                        : m.status === 'cancelled' || m.status === 'declined'
                        ? 'bg-red-50 text-red-700 border-red-200'
                        : 'bg-purple-50 text-purple-800 border-purple-200'
                    }`}>
                      {m.status === 'replacement_offered' ? 'Replacement Offered!' : m.status.replace('_', ' ')}
                    </span>
                    <span className="text-[11px] font-semibold text-slate-600 capitalize">
                      Readiness: <strong>{m.readiness_status.replace('_', ' ')}</strong>
                    </span>
                  </div>
                </div>

                {m.needs_reconfirmation && (
                  <div className="p-3 rounded-xl bg-orange-50 border border-orange-200 text-xs text-orange-900 font-semibold">
                    Mission details were updated by the organisation. Please review the new schedule and reconfirm your participation.
                  </div>
                )}

                <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 bg-slate-50 p-3.5 rounded-xl border border-slate-100 text-xs text-slate-700">
                  <div className="flex items-center gap-2">
                    <Calendar className="w-4 h-4 text-[#0F9D8A]" />
                    <span>{m.mission_date}</span>
                  </div>
                  <div className="flex items-center gap-2">
                    <Clock className="w-4 h-4 text-[#0F9D8A]" />
                    <span>{m.start_time && m.end_time ? `${m.start_time} - ${m.end_time}` : m.time_slot}</span>
                  </div>
                  <div className="flex items-center gap-2">
                    <MapPin className="w-4 h-4 text-[#F28C28]" />
                    <span>{m.location}</span>
                  </div>
                </div>

                {(m.mentor_name || m.team_leader_name || (m.trainings && m.trainings.length > 0)) && (
                  <div className="flex flex-wrap gap-3 text-xs text-slate-600">
                    {m.team_leader_name && <span>Team Leader: <strong>{m.team_leader_name}</strong></span>}
                    {m.mentor_name && <span>Assigned Mentor: <strong className="text-[#0F9D8A]">{m.mentor_name}</strong></span>}
                    {m.trainings && m.trainings.length > 0 && (
                      <span className="flex items-center gap-1">
                        <BookOpen className="w-3.5 h-3.5 text-[#0F9D8A]" />
                        Training: {m.trainings.map((t) => `${t.title} (${t.status.replace('_', ' ')})`).join(', ')}
                      </span>
                    )}
                  </div>
                )}

                {/* Action Buttons */}
                <div className="flex flex-wrap items-center gap-2 pt-2 border-t border-slate-100">
                  {canAccept && (
                    <button
                      onClick={() => handleAccept(m.application_id)}
                      className="px-4 py-2 rounded-xl bg-[#0F9D8A] hover:bg-[#0C8575] text-white text-xs font-bold flex items-center gap-1.5"
                    >
                      <CheckCircle2 className="w-3.5 h-3.5" />
                      {m.status === 'replacement_offered'
                        ? 'Accept Primary Replacement'
                        : m.assignment_type === 'backup'
                        ? 'Confirm Standby Availability'
                        : m.needs_reconfirmation
                        ? 'Reconfirm Participation'
                        : 'Accept Assignment'}
                    </button>
                  )}

                  {canDecline && (
                    <button
                      onClick={() => handleDecline(m.application_id)}
                      className="px-3.5 py-2 rounded-xl bg-red-50 hover:bg-red-100 text-red-700 border border-red-200 text-xs font-bold flex items-center gap-1.5"
                    >
                      <XCircle className="w-3.5 h-3.5" /> Decline
                    </button>
                  )}

                  {m.status === 'confirmed' && !m.checklist_completed && (
                    <button
                      onClick={() => handleChecklist(m.application_id)}
                      className="px-3.5 py-2 rounded-xl bg-teal-50 hover:bg-teal-100 text-[#0F9D8A] border border-teal-200 text-xs font-bold flex items-center gap-1.5"
                    >
                      <Sparkles className="w-3.5 h-3.5" /> Confirm Preparation Checklist
                    </button>
                  )}

                  {canCancel && (
                    <button
                      onClick={() => {
                        setCancelModal(m);
                        setCancelReason('');
                      }}
                      className="px-3.5 py-2 rounded-xl border border-slate-200 hover:bg-red-50 hover:text-red-700 text-slate-600 text-xs font-bold"
                    >
                      Cancel Participation
                    </button>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* Cancel Modal */}
      {cancelModal && (
        <div className="fixed inset-0 z-50 bg-slate-900/50 backdrop-blur-xs flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl border border-slate-200 max-w-md w-full p-6 shadow-2xl space-y-4">
            <h3 className="text-lg font-extrabold text-[#0F2744]">Cancel Participation</h3>
            <p className="text-xs text-slate-500">
              Cancelling a primary assignment will automatically notify the organisation and offer the position to an eligible standby volunteer.
            </p>
            <form onSubmit={handleCancelSubmit} className="space-y-3">
              <textarea
                rows={3}
                required
                placeholder="Reason for cancellation..."
                value={cancelReason}
                onChange={(e) => setCancelReason(e.target.value)}
                className="w-full rounded-xl border border-slate-200 p-3 text-sm"
              />
              <div className="flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setCancelModal(null)}
                  className="px-4 py-2 rounded-xl border border-slate-200 text-xs font-bold text-slate-600"
                >
                  Keep Assignment
                </button>
                <button
                  type="submit"
                  className="px-4 py-2 rounded-xl bg-red-600 text-white text-xs font-bold"
                >
                  Confirm Cancellation
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
