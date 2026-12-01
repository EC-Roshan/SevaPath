import React, { useState, useEffect } from 'react';
import { api } from '../api';
import {
  MapPin,
  Clock,
  Calendar,
  CheckCircle2,
  AlertCircle,
  Play,
  LogIn,
  LogOut,
  ClipboardCheck,
} from 'lucide-react';

export default function VolunteerActiveMissionTab() {
  const [activeMissions, setActiveMissions] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [successMsg, setSuccessMsg] = useState('');
  const [noteDrafts, setNoteDrafts] = useState({});

  const loadActive = async () => {
    try {
      setLoading(true);
      setError('');
      const data = await api.getVolunteerActiveMissions();
      setActiveMissions(data);
    } catch (err) {
      setError(err.message || 'Failed to load active missions.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadActive();
  }, []);

  const handleCheckIn = async (appId) => {
    try {
      setError('');
      const res = await api.checkInAssignment(appId);
      setSuccessMsg(res.message);
      await loadActive();
    } catch (err) {
      setError(err.message);
    }
  };

  const handleCheckOut = async (appId) => {
    try {
      setError('');
      const res = await api.checkOutAssignment(appId);
      setSuccessMsg(`${res.message} Total duration: ${res.total_duration_minutes} mins.`);
      await loadActive();
    } catch (err) {
      setError(err.message);
    }
  };

  const handleTaskUpdate = async (taskAssignId, status) => {
    try {
      setError('');
      const res = await api.updateVolunteerTask(taskAssignId, {
        status,
        completion_note: status === 'completed' ? (noteDrafts[taskAssignId] || 'Completed on site') : null,
      });
      setSuccessMsg(res.message);
      await loadActive();
    } catch (err) {
      setError(err.message);
    }
  };

  if (loading) {
    return (
      <div className="p-10 text-center text-sm text-slate-500 bg-white rounded-2xl border border-slate-200">
        Loading active mission execution...
      </div>
    );
  }

  return (
    <div className="space-y-5">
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

      {activeMissions.length === 0 ? (
        <div className="p-10 text-center text-sm text-slate-500 bg-white rounded-2xl border border-slate-200">
          No active missions in Ready or In Progress state right now. Check &quot;My Missions&quot; for upcoming confirmed missions.
        </div>
      ) : (
        activeMissions.map((m) => (
          <div key={m.application_id} className="bg-white rounded-2xl border border-slate-200 p-5 sm:p-6 shadow-2xs space-y-5">
            <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-3 border-b border-slate-100 pb-4">
              <div>
                <div className="flex flex-wrap items-center gap-2 mb-1">
                  <span className="px-2.5 py-0.5 rounded-full text-xs font-bold bg-orange-100 text-[#F28C28] capitalize">
                    {m.mission_status.replace('_', ' ')}
                  </span>
                  <span className="px-2.5 py-0.5 rounded-full text-xs font-bold bg-teal-50 text-[#0F9D8A] capitalize">
                    Attendance: {m.attendance_status.replace('_', ' ')}
                  </span>
                </div>
                <h3 className="text-xl font-extrabold text-[#0F2744]">{m.mission_title}</h3>
                <p className="text-xs text-slate-600 mt-0.5">
                  Role: <strong>{m.role_name}</strong>
                  {m.team_leader_name && <> • Team Leader: <strong>{m.team_leader_name}</strong></>}
                  {m.mentor_name && <> • Mentor: <strong>{m.mentor_name}</strong></>}
                </p>
              </div>

              <div className="flex flex-wrap gap-2">
                {m.attendance_status === 'not_checked_in' && (
                  <button
                    onClick={() => handleCheckIn(m.application_id)}
                    className="px-4 py-2.5 rounded-xl bg-[#0F9D8A] hover:bg-[#0C8575] text-white text-xs font-bold flex items-center gap-1.5 shadow-sm"
                  >
                    <LogIn className="w-4 h-4" /> Check In Now
                  </button>
                )}
                {m.attendance_status === 'checked_in' && (
                  <button
                    onClick={() => handleCheckOut(m.application_id)}
                    className="px-4 py-2.5 rounded-xl bg-[#F28C28] hover:bg-[#d97719] text-white text-xs font-bold flex items-center gap-1.5 shadow-sm"
                  >
                    <LogOut className="w-4 h-4" /> Check Out
                  </button>
                )}
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 bg-slate-50 p-3.5 rounded-xl border border-slate-100 text-xs text-slate-700">
              <div className="flex items-center gap-2"><Calendar className="w-4 h-4 text-[#0F9D8A]" /> {m.mission_date}</div>
              <div className="flex items-center gap-2"><Clock className="w-4 h-4 text-[#0F9D8A]" /> {m.time_slot}</div>
              <div className="flex items-center gap-2"><MapPin className="w-4 h-4 text-[#F28C28]" /> {m.location}</div>
            </div>

            {m.role_responsibilities && (
              <div className="text-xs text-slate-600 bg-teal-50/40 p-3.5 rounded-xl border border-teal-100">
                <strong className="text-[#0F2744]">Role Instructions:</strong> {m.role_responsibilities}
              </div>
            )}

            {/* Assigned Tasks */}
            <div className="space-y-3">
              <h4 className="text-sm font-extrabold text-[#0F2744] flex items-center gap-2">
                <ClipboardCheck className="w-4 h-4 text-[#0F9D8A]" /> Assigned Tasks ({m.tasks.length})
              </h4>
              {m.tasks.length === 0 ? (
                <div className="text-xs text-slate-400 italic">No specific tasks assigned to you yet.</div>
              ) : (
                <div className="space-y-2.5">
                  {m.tasks.map((t) => (
                    <div key={t.task_assignment_id} className="p-4 rounded-xl bg-slate-50 border border-slate-200 space-y-2 text-xs">
                      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                        <div>
                          <div className="flex items-center gap-2">
                            <span className="font-bold text-sm text-[#0F2744]">{t.title}</span>
                            <span className="px-2 py-0.5 rounded-full bg-white border border-slate-200 capitalize font-semibold">
                              {t.priority}
                            </span>
                            <span className="px-2 py-0.5 rounded-full bg-teal-50 text-[#0F9D8A] font-bold capitalize">
                              {t.status.replace('_', ' ')}
                            </span>
                          </div>
                          {t.description && <p className="text-slate-600 mt-0.5">{t.description}</p>}
                        </div>

                        <div className="flex items-center gap-2">
                          {t.status === 'pending' && (
                            <button
                              onClick={() => handleTaskUpdate(t.task_assignment_id, 'in_progress')}
                              className="px-3 py-1.5 rounded-lg bg-[#0F2744] text-white font-bold flex items-center gap-1"
                            >
                              <Play className="w-3 h-3" /> Start Task
                            </button>
                          )}
                          {t.status === 'in_progress' && (
                            <button
                              onClick={() => handleTaskUpdate(t.task_assignment_id, 'completed')}
                              className="px-3 py-1.5 rounded-lg bg-[#0F9D8A] text-white font-bold flex items-center gap-1"
                            >
                              <CheckCircle2 className="w-3.5 h-3.5" /> Mark Completed
                            </button>
                          )}
                        </div>
                      </div>

                      {t.status === 'in_progress' && (
                        <input
                          type="text"
                          placeholder="Optional completion note..."
                          value={noteDrafts[t.task_assignment_id] || ''}
                          onChange={(e) => setNoteDrafts({ ...noteDrafts, [t.task_assignment_id]: e.target.value })}
                          className="w-full rounded-lg border border-slate-200 px-3 py-1.5 text-xs bg-white"
                        />
                      )}
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        ))
      )}
    </div>
  );
}
