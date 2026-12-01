import React, { useState, useEffect } from 'react';
import { api } from '../api';
import {
  CheckCircle2,
  AlertCircle,
  ClipboardCheck,
  Clock,
  Plus,
  RefreshCw,
  ShieldAlert,
} from 'lucide-react';

export default function MissionDayTab({ missions = [], selectedMissionId, onSelectMission, onMissionUpdated }) {
  const [missionDay, setMissionDay] = useState(null);
  const [backups, setBackups] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [successMsg, setSuccessMsg] = useState('');

  // Task creation form
  const [taskTitle, setTaskTitle] = useState('');
  const [taskDesc, setTaskDesc] = useState('');
  const [taskPriority, setTaskPriority] = useState('medium');
  const [taskRoleId, setTaskRoleId] = useState('');
  const [taskVolIds, setTaskVolIds] = useState([]);

  // Manual backup offer
  const [manualOffer, setManualOffer] = useState({ vacated_application_id: '', replacement_volunteer_id: '' });

  const selectedMission = missions.find((m) => m.id === selectedMissionId) || null;

  const loadData = async () => {
    if (!selectedMissionId) return;
    try {
      setLoading(true);
      setError('');
      const [md, bk] = await Promise.all([
        api.getMissionDayDashboard(selectedMissionId),
        api.getMissionBackups(selectedMissionId),
      ]);
      setMissionDay(md);
      setBackups(bk);
    } catch (err) {
      setError(err.message || 'Failed to load Mission Day & Backup data.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, [selectedMissionId]);

  const handleToggleDemoOverride = async () => {
    if (!missionDay) return;
    try {
      setError('');
      const res = await api.toggleDemoAttendanceOverride(
        selectedMissionId,
        !missionDay.mission.demo_attendance_override
      );
      setSuccessMsg(res.message);
      await loadData();
    } catch (err) {
      setError(err.message);
    }
  };

  const handleVerifyAttendance = async (attId, status = 'verified') => {
    try {
      setError('');
      const res = await api.verifyOrCorrectAttendance(attId, { status });
      setSuccessMsg(res.message);
      await loadData();
    } catch (err) {
      setError(err.message);
    }
  };

  const handleMarkAbsent = async (appId) => {
    try {
      setError('');
      const res = await api.markVolunteerAbsent(appId, 'Marked absent on mission day');
      setSuccessMsg(res.message);
      await loadData();
    } catch (err) {
      setError(err.message);
    }
  };

  const handleCreateTask = async (e) => {
    e.preventDefault();
    if (!taskTitle.trim()) return;
    try {
      setError('');
      await api.createMissionTask(selectedMissionId, {
        title: taskTitle,
        description: taskDesc,
        priority: taskPriority,
        mission_role_id: taskRoleId ? Number(taskRoleId) : null,
        assigned_volunteer_ids: taskVolIds,
      });
      setTaskTitle('');
      setTaskDesc('');
      setTaskVolIds([]);
      setSuccessMsg('Mission task created and assigned.');
      await loadData();
    } catch (err) {
      setError(err.message);
    }
  };

  const handleResolveTask = async (taskId, status) => {
    let note = null;
    if (status === 'cancelled') {
      note = window.prompt('Provide an explanation for cancelling/resolving this incomplete task:');
      if (!note) return;
    }
    try {
      setError('');
      const res = await api.resolveMissionTask(taskId, status, note);
      setSuccessMsg(res.message);
      await loadData();
    } catch (err) {
      setError(err.message);
    }
  };

  const handleCompleteMission = async () => {
    try {
      setError('');
      const res = await api.completeMission(selectedMissionId, 'All attendance and tasks verified.');
      setSuccessMsg(res.message);
      await loadData();
      if (onMissionUpdated) onMissionUpdated();
    } catch (err) {
      setError(err.message);
    }
  };

  const handleManualBackupOffer = async (e) => {
    e.preventDefault();
    if (!manualOffer.vacated_application_id || !manualOffer.replacement_volunteer_id) return;
    try {
      setError('');
      const res = await api.manualBackupOffer(
        selectedMissionId,
        Number(manualOffer.vacated_application_id),
        Number(manualOffer.replacement_volunteer_id)
      );
      setSuccessMsg(res.explanation || 'Replacement offer sent.');
      await loadData();
    } catch (err) {
      setError(err.message);
    }
  };

  if (missions.length === 0) {
    return (
      <div className="bg-white rounded-2xl border border-slate-200 p-10 text-center text-sm text-slate-500">
        Create a mission first to manage backups and mission day execution.
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Header Bar */}
      <div className="bg-white rounded-2xl border border-slate-200 p-5 flex flex-col lg:flex-row lg:items-center justify-between gap-4">
        <div>
          <label className="block text-[11px] font-bold text-slate-500 uppercase mb-1">Select Mission</label>
          <select
            value={selectedMissionId || ''}
            onChange={(e) => onSelectMission && onSelectMission(Number(e.target.value))}
            className="rounded-xl border border-slate-200 px-3 py-2 text-sm font-bold text-[#0F2744] bg-slate-50"
          >
            {missions.map((m) => (
              <option key={m.id} value={m.id}>
                {m.title} ({m.date} • {m.status})
              </option>
            ))}
          </select>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {missionDay && (
            <button
              onClick={handleToggleDemoOverride}
              className={`px-3.5 py-2 rounded-xl text-xs font-bold border transition-colors ${
                missionDay.mission.demo_attendance_override
                  ? 'bg-orange-100 text-[#F28C28] border-orange-300'
                  : 'bg-slate-50 text-slate-700 border-slate-200'
              }`}
            >
              Demo Timing Override: {missionDay.mission.demo_attendance_override ? 'ON' : 'OFF'}
            </button>
          )}
          <button
            onClick={loadData}
            className="px-3.5 py-2 rounded-xl bg-slate-100 hover:bg-slate-200 text-xs font-bold text-[#0F2744] flex items-center gap-1"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} /> Refresh
          </button>
          {missionDay?.mission.status === 'in_progress' && (
            <button
              onClick={handleCompleteMission}
              className="px-4 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold flex items-center gap-1.5"
            >
              <CheckCircle2 className="w-4 h-4" /> Complete Mission
            </button>
          )}
        </div>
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

      {/* MISSION DAY METRICS & ATTENDANCE */}
      {missionDay && (
        <div className="space-y-6">
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
            {[
              { label: 'Confirmed Primary', val: missionDay.metrics.confirmed_primary_count },
              { label: 'Standby Backups', val: missionDay.metrics.standby_count },
              { label: 'Ready', val: missionDay.metrics.ready_count },
              { label: 'Checked In', val: missionDay.metrics.checked_in_count },
              { label: 'Verified Attendance', val: missionDay.metrics.verified_count },
              {
                label: 'Tasks Done',
                val: `${missionDay.metrics.completed_tasks}/${missionDay.metrics.total_tasks}`,
              },
            ].map((card) => (
              <div key={card.label} className="bg-white p-4 rounded-2xl border border-slate-200">
                <div className="text-[11px] font-bold text-slate-500 uppercase">{card.label}</div>
                <div className="text-2xl font-black text-[#0F2744] mt-1">{card.val}</div>
              </div>
            ))}
          </div>

          {/* Attendance Table */}
          <div className="bg-white rounded-2xl border border-slate-200 p-5 space-y-3">
            <h3 className="text-base font-extrabold text-[#0F2744] flex items-center gap-2">
              <Clock className="w-4 h-4 text-[#0F9D8A]" /> Mission Day Attendance
            </h3>
            {missionDay.confirmed_primary.length === 0 ? (
              <div className="text-xs text-slate-400 italic">No confirmed primary volunteers yet.</div>
            ) : (
              <div className="space-y-2">
                {missionDay.confirmed_primary.map((v) => (
                  <div
                    key={v.application_id}
                    className="p-3.5 rounded-xl bg-slate-50 border border-slate-200 flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs"
                  >
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-extrabold text-sm text-[#0F2744]">{v.volunteer_name}</span>
                        <span className="px-2 py-0.5 rounded-full bg-white border border-slate-200 font-semibold">
                          {v.role_name}
                        </span>
                        <span className="px-2 py-0.5 rounded-full bg-teal-50 text-[#0F9D8A] font-bold capitalize">
                          Readiness: {v.readiness_status.replace('_', ' ')}
                        </span>
                        <span className="px-2 py-0.5 rounded-full bg-indigo-50 text-indigo-800 font-bold capitalize">
                          Attendance: {v.attendance_status.replace('_', ' ')}
                        </span>
                      </div>
                      {v.total_duration_minutes != null && (
                        <div className="text-slate-500 mt-0.5">Duration: {v.total_duration_minutes} mins</div>
                      )}
                    </div>

                    <div className="flex flex-wrap items-center gap-2">
                      {v.attendance_id && v.attendance_status !== 'verified' && v.attendance_status !== 'absent' && (
                        <button
                          onClick={() => handleVerifyAttendance(v.attendance_id, 'verified')}
                          className="px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white font-bold"
                        >
                          Verify Attendance
                        </button>
                      )}
                      {v.attendance_status === 'not_checked_in' && (
                        <button
                          onClick={() => handleMarkAbsent(v.application_id)}
                          className="px-3 py-1.5 rounded-lg bg-red-50 hover:bg-red-100 text-red-700 border border-red-200 font-bold"
                        >
                          Mark Absent
                        </button>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Task Management */}
          <div className="bg-white rounded-2xl border border-slate-200 p-5 space-y-4">
            <h3 className="text-base font-extrabold text-[#0F2744] flex items-center gap-2">
              <ClipboardCheck className="w-4 h-4 text-[#0F9D8A]" /> Mission Tasks ({missionDay.tasks.length})
            </h3>

            <form onSubmit={handleCreateTask} className="grid grid-cols-1 sm:grid-cols-4 gap-2 bg-slate-50 p-3.5 rounded-xl border border-slate-200 text-xs">
              <input
                type="text"
                required
                placeholder="Task title (e.g. Pack 200 meal kits)"
                value={taskTitle}
                onChange={(e) => setTaskTitle(e.target.value)}
                className="rounded-lg border border-slate-200 px-3 py-2 bg-white"
              />
              <input
                type="text"
                placeholder="Description (optional)"
                value={taskDesc}
                onChange={(e) => setTaskDesc(e.target.value)}
                className="rounded-lg border border-slate-200 px-3 py-2 bg-white"
              />
              <select
                value={taskRoleId}
                onChange={(e) => setTaskRoleId(e.target.value)}
                className="rounded-lg border border-slate-200 px-2.5 py-2 bg-white"
              >
                <option value="">All Roles</option>
                {(selectedMission?.roles || []).map((r) => (
                  <option key={r.id} value={r.id}>{r.role_name}</option>
                ))}
              </select>
              <div className="flex gap-2">
                <select
                  value={taskPriority}
                  onChange={(e) => setTaskPriority(e.target.value)}
                  className="rounded-lg border border-slate-200 px-2 py-2 bg-white"
                >
                  <option value="low">Low</option>
                  <option value="medium">Medium</option>
                  <option value="high">High</option>
                </select>
                <button type="submit" className="flex-1 px-3 py-2 rounded-lg bg-[#0F2744] text-white font-bold flex items-center justify-center gap-1">
                  <Plus className="w-3.5 h-3.5" /> Add Task
                </button>
              </div>
              {missionDay.confirmed_primary.length > 0 && (
                <div className="sm:col-span-4 flex flex-wrap items-center gap-2 pt-1">
                  <span className="font-bold text-slate-600">Assign to:</span>
                  {missionDay.confirmed_primary.map((v) => (
                    <label key={v.volunteer_id} className="inline-flex items-center gap-1 bg-white px-2.5 py-1 rounded-lg border border-slate-200 cursor-pointer">
                      <input
                        type="checkbox"
                        checked={taskVolIds.includes(v.volunteer_id)}
                        onChange={(e) =>
                          setTaskVolIds((prev) =>
                            e.target.checked
                              ? [...prev, v.volunteer_id]
                              : prev.filter((id) => id !== v.volunteer_id)
                          )
                        }
                      />
                      <span>{v.volunteer_name}</span>
                    </label>
                  ))}
                </div>
              )}
            </form>

            {missionDay.tasks.length > 0 && (
              <div className="space-y-2">
                {missionDay.tasks.map((t) => (
                  <div key={t.id} className="p-3.5 rounded-xl bg-slate-50 border border-slate-200 flex flex-col sm:flex-row sm:items-center justify-between gap-2 text-xs">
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
                      {t.description && <p className="text-slate-500 mt-0.5">{t.description}</p>}
                      {t.assignees.length > 0 && (
                        <div className="text-slate-600 mt-1">
                          Assignees: {t.assignees.map((a) => `${a.volunteer_name} (${a.status})`).join(', ')}
                        </div>
                      )}
                    </div>
                    <div className="flex items-center gap-2">
                      {t.status !== 'verified' && t.status !== 'cancelled' && (
                        <>
                          <button
                            onClick={() => handleResolveTask(t.id, 'verified')}
                            className="px-3 py-1.5 rounded-lg bg-emerald-600 text-white font-bold"
                          >
                            Verify Task
                          </button>
                          <button
                            onClick={() => handleResolveTask(t.id, 'cancelled')}
                            className="px-3 py-1.5 rounded-lg bg-red-50 text-red-700 border border-red-200 font-bold"
                          >
                            Cancel Task
                          </button>
                        </>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {/* BACKUP MANAGEMENT (TASK 8.4) */}
      {backups && (
        <div className="bg-white rounded-2xl border border-slate-200 p-5 space-y-4">
          <h3 className="text-base font-extrabold text-[#0F2744] flex items-center gap-2">
            <ShieldAlert className="w-4 h-4 text-[#F28C28]" /> Backup Management &amp; Activation History
          </h3>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-xs">
            <div className="p-4 rounded-xl bg-slate-50 border border-slate-200">
              <div className="font-bold text-slate-600 uppercase mb-2">Standby Volunteers ({backups.standby_volunteers.length})</div>
              {backups.standby_volunteers.length === 0 ? (
                <div className="text-slate-400 italic">None on standby.</div>
              ) : (
                backups.standby_volunteers.map((s) => (
                  <div key={s.application_id} className="py-1 border-b border-slate-100 last:border-0">
                    <strong>{s.volunteer_name}</strong> • {s.role_name} ({s.match_score} pts)
                  </div>
                ))
              )}
            </div>

            <div className="p-4 rounded-xl bg-orange-50/40 border border-orange-200">
              <div className="font-bold text-[#F28C28] uppercase mb-2">Pending Replacement Offers ({backups.pending_offers.length})</div>
              {backups.pending_offers.length === 0 ? (
                <div className="text-slate-400 italic">No pending offers.</div>
              ) : (
                backups.pending_offers.map((o) => (
                  <div key={o.application_id} className="py-1 border-b border-orange-100 last:border-0">
                    <strong>{o.volunteer_name}</strong> offered {o.role_name}
                  </div>
                ))
              )}
            </div>

            <div className="p-4 rounded-xl bg-red-50/40 border border-red-200">
              <div className="font-bold text-red-700 uppercase mb-2">Current Vacancies ({backups.vacancies.length})</div>
              {backups.vacancies.length === 0 ? (
                <div className="text-slate-400 italic">No open vacancies.</div>
              ) : (
                backups.vacancies.map((v) => (
                  <div key={v.role_id} className="py-1 border-b border-red-100 last:border-0">
                    <strong>{v.role_name}</strong>: {v.unfilled_count} unfilled
                  </div>
                ))
              )}
            </div>
          </div>

          {/* Manual Override Form if vacancies & standby exist */}
          {backups.vacancies.length > 0 && backups.standby_volunteers.length > 0 && (
            <form onSubmit={handleManualBackupOffer} className="flex flex-wrap items-center gap-2 bg-slate-50 p-3 rounded-xl border border-slate-200 text-xs">
              <span className="font-bold text-[#0F2744]">Manual Backup Offer:</span>
              <select
                required
                value={manualOffer.vacated_application_id}
                onChange={(e) => setManualOffer({ ...manualOffer, vacated_application_id: e.target.value })}
                className="rounded-lg border border-slate-200 px-2.5 py-1.5 bg-white"
              >
                <option value="">Select Vacated Position...</option>
                {backups.vacancies.flatMap((v) =>
                  v.vacated_applications.map((va) => (
                    <option key={va.application_id} value={va.application_id}>
                      {v.role_name} (Vacated by {va.volunteer_name})
                    </option>
                  ))
                )}
              </select>
              <select
                required
                value={manualOffer.replacement_volunteer_id}
                onChange={(e) => setManualOffer({ ...manualOffer, replacement_volunteer_id: e.target.value })}
                className="rounded-lg border border-slate-200 px-2.5 py-1.5 bg-white"
              >
                <option value="">Select Standby Volunteer...</option>
                {backups.standby_volunteers.map((s) => (
                  <option key={s.volunteer_id} value={s.volunteer_id}>
                    {s.volunteer_name} ({s.role_name})
                  </option>
                ))}
              </select>
              <button type="submit" className="px-3 py-1.5 rounded-lg bg-[#0F2744] text-white font-bold">
                Send Replacement Offer
              </button>
            </form>
          )}

          {/* Activation History */}
          {backups.history.length > 0 && (
            <div className="space-y-2">
              <div className="text-xs font-bold text-slate-600 uppercase">Activation Log</div>
              {backups.history.map((h) => (
                <div key={h.id} className="p-3 rounded-xl bg-slate-50 border border-slate-200 text-xs flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                  <div>
                    <span className="font-bold text-[#0F2744]">{h.role_name}</span> • Trigger:{' '}
                    <span className="capitalize font-semibold">{h.trigger_reason.replace('_', ' ')}</span> • Vacated by{' '}
                    {h.vacated_volunteer_name} → Replacement: <strong>{h.replacement_volunteer_name}</strong>
                    {h.selection_explanation && <div className="text-slate-500 mt-0.5">{h.selection_explanation}</div>}
                  </div>
                  <span className="px-2.5 py-0.5 rounded-full bg-white border border-slate-200 font-bold capitalize shrink-0">
                    {h.status}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
