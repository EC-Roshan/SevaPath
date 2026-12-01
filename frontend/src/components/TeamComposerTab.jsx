import React, { useState, useEffect } from 'react';
import { api } from '../api';
import {
  Sparkles,
  Users,
  Award,
  AlertCircle,
  CheckCircle2,
  Save,
  Trash2,
  ArrowLeftRight,
  Crown,
} from 'lucide-react';

export default function TeamComposerTab({ missions = [], selectedMissionId, onSelectMission }) {
  const [teamData, setTeamData] = useState(null);
  const [primaryTeam, setPrimaryTeam] = useState([]);
  const [backupTeam, setBackupTeam] = useState([]);
  const [leaderId, setLeaderId] = useState(null);
  const [notes, setNotes] = useState('');
  const [eligibleByRole, setEligibleByRole] = useState({});
  const [loading, setLoading] = useState(false);
  const [generating, setGenerating] = useState(false);
  const [saving, setSaving] = useState(false);
  const [finalizing, setFinalizing] = useState(false);
  const [error, setError] = useState('');
  const [successMsg, setSuccessMsg] = useState('');

  const loadSavedTeam = async (missionId) => {
    if (!missionId) return;
    try {
      setLoading(true);
      setError('');
      const data = await api.getSavedMissionTeam(missionId);
      setTeamData(data);
      setPrimaryTeam(data.primary_team || []);
      setBackupTeam(data.backup_team || []);
      setLeaderId(data.leader_volunteer_id || null);
      setNotes(data.notes || '');
      setEligibleByRole(data.eligible_candidates_by_role || {});
    } catch (err) {
      setError(err.message || 'Failed to load team data.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (selectedMissionId) {
      loadSavedTeam(selectedMissionId);
    }
  }, [selectedMissionId]);

  const handleGenerateSuggestedTeam = async () => {
    if (!selectedMissionId) return;
    try {
      setGenerating(true);
      setError('');
      setSuccessMsg('');
      const data = await api.suggestMissionTeam(selectedMissionId);
      setTeamData(data);
      setPrimaryTeam(data.primary_team || []);
      setBackupTeam(data.backup_team || []);
      setLeaderId(data.leader_volunteer_id || null);
      setEligibleByRole(data.eligible_candidates_by_role || {});
      setSuccessMsg(
        'Generated deterministic Smart Team suggestion! Review roles, leader, and mentor pairings, then click "Save Proposed Team".'
      );
    } catch (err) {
      setError(err.message || 'Failed to generate suggested team.');
    } finally {
      setGenerating(false);
    }
  };

  const handleSaveTeam = async () => {
    if (!selectedMissionId) return;
    try {
      setSaving(true);
      setError('');
      setSuccessMsg('');
      const members = [
        ...primaryTeam.map((m) => ({
          mission_role_id: m.mission_role_id,
          volunteer_id: m.volunteer_id,
          assignment_type: 'primary',
          is_leader: m.volunteer_id === leaderId,
          mentor_volunteer_id: m.mentor_volunteer_id || null,
          match_score: m.match_score,
          recommendation_reason: m.recommendation_reason,
        })),
        ...backupTeam.map((m) => ({
          mission_role_id: m.mission_role_id,
          volunteer_id: m.volunteer_id,
          assignment_type: 'backup',
          is_leader: false,
          mentor_volunteer_id: null,
          match_score: m.match_score,
          recommendation_reason: m.recommendation_reason,
        })),
      ];
      const res = await api.saveMissionTeam(selectedMissionId, {
        leader_volunteer_id: leaderId,
        notes,
        members,
      });
      setSuccessMsg(res.message);
      await loadSavedTeam(selectedMissionId);
    } catch (err) {
      setError(err.message || 'Failed to save proposed team.');
    } finally {
      setSaving(false);
    }
  };

  const handleFinalizeTeam = async () => {
    if (!selectedMissionId) return;
    try {
      setFinalizing(true);
      setError('');
      setSuccessMsg('');
      const res = await api.finalizeTeamAssignments(selectedMissionId);
      setSuccessMsg(res.message);
      await loadSavedTeam(selectedMissionId);
    } catch (err) {
      setError(err.message || 'Failed to finalize team assignments.');
    } finally {
      setFinalizing(false);
    }
  };

  const assignedIds = new Set([
    ...primaryTeam.map((m) => m.volunteer_id),
    ...backupTeam.map((m) => m.volunteer_id),
  ]);

  const handleRemoveMember = (volId, type) => {
    if (type === 'primary') {
      setPrimaryTeam((prev) =>
        prev
          .filter((m) => m.volunteer_id !== volId)
          .map((m) => (m.mentor_volunteer_id === volId ? { ...m, mentor_volunteer_id: null, mentor_name: null } : m))
      );
      if (leaderId === volId) setLeaderId(null);
    } else {
      setBackupTeam((prev) => prev.filter((m) => m.volunteer_id !== volId));
    }
  };

  const handleToggleAssignment = (member, currentType) => {
    const roleCov = (teamData?.role_coverage || []).find((r) => r.role_id === member.mission_role_id);
    const needed = roleCov?.people_needed || 1;
    const currentPrimaryInRole = primaryTeam.filter((m) => m.mission_role_id === member.mission_role_id).length;

    if (currentType === 'backup') {
      if (currentPrimaryInRole >= needed) {
        setError(`Role '${member.role_name}' is already at full primary capacity (${needed}/${needed}).`);
        return;
      }
      setBackupTeam((prev) => prev.filter((m) => m.volunteer_id !== member.volunteer_id));
      setPrimaryTeam((prev) => [...prev, { ...member, assignment_type: 'primary' }]);
    } else {
      setPrimaryTeam((prev) =>
        prev
          .filter((m) => m.volunteer_id !== member.volunteer_id)
          .map((m) =>
            m.mentor_volunteer_id === member.volunteer_id
              ? { ...m, mentor_volunteer_id: null, mentor_name: null }
              : m
          )
      );
      if (leaderId === member.volunteer_id) setLeaderId(null);
      setBackupTeam((prev) => [
        ...prev,
        { ...member, assignment_type: 'backup', is_leader: false, mentor_volunteer_id: null, mentor_name: null },
      ]);
    }
    setError('');
  };

  const handleReplaceMember = (oldMember, newVolunteerIdStr, type) => {
    const newVolId = Number(newVolunteerIdStr);
    if (!newVolId) return;
    const candidates = eligibleByRole[oldMember.mission_role_id] || [];
    const cand = candidates.find((c) => c.volunteer_id === newVolId);
    if (!cand) return;

    const replacement = {
      mission_role_id: oldMember.mission_role_id,
      role_name: oldMember.role_name,
      volunteer_id: cand.volunteer_id,
      volunteer_name: cand.volunteer_name,
      experience_level: cand.experience_level,
      skills: cand.skills || [],
      neighbourhood_name: cand.neighbourhood_name,
      assignment_type: type,
      is_leader: false,
      mentor_volunteer_id: null,
      mentor_name: null,
      match_score: cand.match_score,
      recommendation_reason: `Selected by organisation (Match ${cand.match_score}/100).`,
    };

    if (type === 'primary') {
      setPrimaryTeam((prev) =>
        prev.map((m) => (m.volunteer_id === oldMember.volunteer_id ? replacement : m))
      );
      if (leaderId === oldMember.volunteer_id) setLeaderId(cand.volunteer_id);
    } else {
      setBackupTeam((prev) =>
        prev.map((m) => (m.volunteer_id === oldMember.volunteer_id ? replacement : m))
      );
    }
  };

  const handleAddCandidateToRole = (roleId, roleName, volunteerIdStr, type) => {
    const volId = Number(volunteerIdStr);
    if (!volId) return;
    const candidates = eligibleByRole[roleId] || [];
    const cand = candidates.find((c) => c.volunteer_id === volId);
    if (!cand) return;

    const memberObj = {
      mission_role_id: roleId,
      role_name: roleName,
      volunteer_id: cand.volunteer_id,
      volunteer_name: cand.volunteer_name,
      experience_level: cand.experience_level,
      skills: cand.skills || [],
      neighbourhood_name: cand.neighbourhood_name,
      assignment_type: type,
      is_leader: false,
      mentor_volunteer_id: null,
      mentor_name: null,
      match_score: cand.match_score,
      recommendation_reason: `Manually added by organisation (Match ${cand.match_score}/100).`,
    };

    if (type === 'primary') {
      setPrimaryTeam((prev) => [...prev, memberObj]);
    } else {
      setBackupTeam((prev) => [...prev, memberObj]);
    }
  };

  const handleAssignMentor = (beginnerVolId, mentorVolIdStr) => {
    const mentorId = mentorVolIdStr ? Number(mentorVolIdStr) : null;
    const mentorObj = primaryTeam.find((m) => m.volunteer_id === mentorId);
    setPrimaryTeam((prev) =>
      prev.map((m) =>
        m.volunteer_id === beginnerVolId
          ? {
              ...m,
              mentor_volunteer_id: mentorId,
              mentor_name: mentorObj ? mentorObj.volunteer_name : null,
            }
          : m
      )
    );
  };

  // Live computed stats from current editor state
  const roleCoverageLive = (teamData?.role_coverage || []).map((rc) => {
    const pCount = primaryTeam.filter((m) => m.mission_role_id === rc.role_id).length;
    const bCount = backupTeam.filter((m) => m.mission_role_id === rc.role_id).length;
    return {
      ...rc,
      primary_assigned: pCount,
      backup_assigned: bCount,
      unfilled: Math.max(0, rc.people_needed - pCount),
    };
  });

  const totalRequired = roleCoverageLive.reduce((acc, r) => acc + r.people_needed, 0);
  const totalPrimary = primaryTeam.length;
  const totalBackup = backupTeam.length;
  const totalUnfilled = Math.max(0, totalRequired - totalPrimary);

  const mentorOptions = primaryTeam.filter(
    (m) => m.experience_level === 'experienced' || m.experience_level === 'some'
  );

  const activePairings = primaryTeam
    .filter((m) => m.mentor_volunteer_id)
    .map((m) => {
      const mentor = primaryTeam.find((p) => p.volunteer_id === m.mentor_volunteer_id);
      return {
        beginner_name: m.volunteer_name,
        mentor_name: mentor?.volunteer_name || m.mentor_name || 'Mentor',
        role_name: m.role_name,
      };
    });

  if (missions.length === 0) {
    return (
      <div className="bg-white rounded-2xl border border-slate-200 p-12 text-center text-sm text-slate-500">
        Create a mission first to use the Smart Team Composer.
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Top Controls */}
      <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-2xs flex flex-col lg:flex-row lg:items-center justify-between gap-4">
        <div className="flex flex-col sm:flex-row sm:items-center gap-3">
          <div>
            <label className="block text-[11px] font-bold text-slate-500 uppercase mb-1">
              Select Mission to Compose Team
            </label>
            <select
              value={selectedMissionId || ''}
              onChange={(e) => onSelectMission && onSelectMission(Number(e.target.value))}
              className="rounded-xl border border-slate-200 px-3 py-2 text-sm font-bold text-[#0F2744] bg-slate-50 focus:outline-none focus:ring-2 focus:ring-[#0F9D8A]"
            >
              {missions.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.title} ({m.date} • {m.status})
                </option>
              ))}
            </select>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={handleGenerateSuggestedTeam}
            disabled={generating || loading}
            className="px-4 py-2.5 rounded-xl bg-[#0F2744] hover:bg-[#0A1B30] disabled:opacity-50 text-white text-xs font-bold flex items-center gap-2 shadow-sm transition-colors"
          >
            <Sparkles className={`w-4 h-4 text-[#0F9D8A] ${generating ? 'animate-spin' : ''}`} />
            {generating ? 'Composing...' : 'Generate Suggested Team'}
          </button>

          <button
            type="button"
            onClick={handleSaveTeam}
            disabled={saving || loading}
            className="px-4 py-2.5 rounded-xl bg-[#0F9D8A] hover:bg-[#0C8575] disabled:opacity-50 text-white text-xs font-bold flex items-center gap-2 shadow-sm transition-colors"
          >
            <Save className="w-4 h-4" />
            {saving ? 'Saving...' : 'Save Proposed Team'}
          </button>

          <button
            type="button"
            onClick={handleFinalizeTeam}
            disabled={finalizing || loading || !teamData?.exists}
            title={!teamData?.exists ? 'Save the proposed team first' : 'Send actionable confirmation invitations to volunteers'}
            className="px-4 py-2.5 rounded-xl bg-[#F28C28] hover:bg-[#d97719] disabled:opacity-50 text-white text-xs font-bold flex items-center gap-2 shadow-sm transition-colors"
          >
            <CheckCircle2 className="w-4 h-4" />
            {finalizing ? 'Sending...' : 'Finalize & Send Invitations'}
          </button>
        </div>
      </div>

      {/* Info Note about Batch 2 Confirmation */}
      <div className="p-3.5 rounded-xl bg-sky-50 border border-sky-200 text-xs text-sky-900 flex items-center gap-2">
        <AlertCircle className="w-4 h-4 text-sky-600 shrink-0" />
        <span>
          <strong>Smart Team Composer (Proposed Plan):</strong> Saving a team records your NGO&apos;s proposed primary/backup roster, team leader, and mentor pairings. Final volunteer confirmation &amp; acceptance will occur in Batch 2.
        </span>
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
        <div className="bg-white rounded-2xl border border-slate-200 p-10 text-center text-sm text-slate-500">
          Loading team composition...
        </div>
      ) : (
        teamData && (
          <>
            {/* Summary Metrics */}
            <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
              <div className="bg-white p-4 rounded-2xl border border-slate-200">
                <div className="text-[11px] font-bold text-slate-500 uppercase">Required Volunteers</div>
                <div className="text-2xl font-black text-[#0F2744] mt-1">{totalRequired}</div>
              </div>
              <div className="bg-white p-4 rounded-2xl border border-emerald-200 bg-emerald-50/30">
                <div className="text-[11px] font-bold text-emerald-700 uppercase">Primary Assigned</div>
                <div className="text-2xl font-black text-[#0F2744] mt-1">{totalPrimary}</div>
              </div>
              <div className="bg-white p-4 rounded-2xl border border-orange-200 bg-orange-50/30">
                <div className="text-[11px] font-bold text-[#F28C28] uppercase">Backup Roster</div>
                <div className="text-2xl font-black text-[#0F2744] mt-1">{totalBackup}</div>
              </div>
              <div className="bg-white p-4 rounded-2xl border border-slate-200">
                <div className="text-[11px] font-bold text-slate-500 uppercase">Unfilled Positions</div>
                <div className={`text-2xl font-black mt-1 ${totalUnfilled > 0 ? 'text-red-600' : 'text-emerald-700'}`}>
                  {totalUnfilled}
                </div>
              </div>
            </div>

            {/* Role Coverage & Unfilled Positions */}
            <div className="bg-white rounded-2xl border border-slate-200 p-5 space-y-3">
              <h3 className="text-sm font-extrabold text-[#0F2744]">Role Coverage &amp; Manual Additions</h3>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                {roleCoverageLive.map((rc) => {
                  const availableCandidates = (eligibleByRole[rc.role_id] || []).filter(
                    (c) => !assignedIds.has(c.volunteer_id)
                  );
                  return (
                    <div key={rc.role_id} className="p-4 rounded-xl bg-slate-50 border border-slate-200 space-y-2">
                      <div className="flex items-center justify-between">
                        <span className="font-bold text-sm text-[#0F2744]">{rc.role_name}</span>
                        <span
                          className={`text-xs font-bold px-2.5 py-0.5 rounded-full ${
                            rc.unfilled > 0
                              ? 'bg-red-100 text-red-700'
                              : 'bg-emerald-100 text-emerald-800'
                          }`}
                        >
                          {rc.primary_assigned} / {rc.people_needed} Primary ({rc.backup_assigned} Backup)
                        </span>
                      </div>
                      {rc.unfilled > 0 && (
                        <div className="text-xs text-red-600 font-semibold">
                          Unfilled: {rc.unfilled} position(s) still open
                        </div>
                      )}
                      {availableCandidates.length > 0 && (
                        <div className="flex items-center gap-2 pt-1">
                          <select
                            defaultValue=""
                            onChange={(e) => {
                              if (e.target.value) {
                                handleAddCandidateToRole(
                                  rc.role_id,
                                  rc.role_name,
                                  e.target.value,
                                  rc.unfilled > 0 ? 'primary' : 'backup'
                                );
                                e.target.value = '';
                              }
                            }}
                            className="flex-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs"
                          >
                            <option value="">
                              + Add eligible volunteer ({rc.unfilled > 0 ? 'as Primary' : 'as Backup'})...
                            </option>
                            {availableCandidates.map((c) => (
                              <option key={c.volunteer_id} value={c.volunteer_id}>
                                {c.volunteer_name} ({c.match_score}% • {c.experience_level})
                              </option>
                            ))}
                          </select>
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            </div>

            {/* Primary Team */}
            <div className="bg-white rounded-2xl border border-slate-200 p-5 space-y-4">
              <div className="flex items-center justify-between">
                <h3 className="text-base font-extrabold text-[#0F2744] flex items-center gap-2">
                  <Users className="w-4 h-4 text-[#0F9D8A]" /> Primary Team ({primaryTeam.length})
                </h3>
              </div>

              {primaryTeam.length === 0 ? (
                <div className="text-xs text-slate-500 py-6 text-center bg-slate-50 rounded-xl border border-dashed border-slate-200">
                  No primary volunteers assigned yet. Click &quot;Generate Suggested Team&quot; to compose a team.
                </div>
              ) : (
                <div className="space-y-3">
                  {primaryTeam.map((m) => {
                    const isLeader = leaderId === m.volunteer_id;
                    const replaceOptions = (eligibleByRole[m.mission_role_id] || []).filter(
                      (c) => !assignedIds.has(c.volunteer_id)
                    );
                    return (
                      <div
                        key={`${m.mission_role_id}-${m.volunteer_id}`}
                        className={`p-4 rounded-xl border space-y-2 ${
                          isLeader ? 'bg-amber-50/40 border-amber-300' : 'bg-slate-50 border-slate-200'
                        }`}
                      >
                        <div className="flex flex-col md:flex-row md:items-center justify-between gap-3">
                          <div>
                            <div className="flex flex-wrap items-center gap-2">
                              <span className="font-extrabold text-sm text-[#0F2744]">{m.volunteer_name}</span>
                              <span className="px-2 py-0.5 rounded-full bg-teal-100 text-[#0F9D8A] text-[11px] font-bold">
                                {m.match_score}/100
                              </span>
                              <span className="px-2 py-0.5 rounded-full bg-white border border-slate-200 text-slate-700 text-[11px] font-semibold capitalize">
                                {m.experience_level}
                              </span>
                              <span className="px-2 py-0.5 rounded-full bg-slate-200/70 text-slate-700 text-[11px] font-semibold">
                                Role: {m.role_name}
                              </span>
                              {isLeader && (
                                <span className="px-2.5 py-0.5 rounded-full bg-[#F28C28] text-white text-[11px] font-bold flex items-center gap-1">
                                  <Crown className="w-3 h-3" /> Team Leader
                                </span>
                              )}
                            </div>
                            <p className="text-xs text-slate-600 mt-1">{m.recommendation_reason}</p>
                          </div>

                          <div className="flex flex-wrap items-center gap-2">
                            {!isLeader && (
                              <button
                                type="button"
                                onClick={() => setLeaderId(m.volunteer_id)}
                                className="px-2.5 py-1.5 rounded-lg bg-white hover:bg-amber-50 border border-slate-200 text-xs font-bold text-[#0F2744] flex items-center gap-1"
                              >
                                <Crown className="w-3 h-3 text-[#F28C28]" /> Set Leader
                              </button>
                            )}
                            <button
                              type="button"
                              onClick={() => handleToggleAssignment(m, 'primary')}
                              className="px-2.5 py-1.5 rounded-lg bg-white hover:bg-orange-50 border border-slate-200 text-xs font-semibold text-slate-700 flex items-center gap-1"
                            >
                              <ArrowLeftRight className="w-3 h-3" /> Move to Backup
                            </button>
                            <button
                              type="button"
                              onClick={() => handleRemoveMember(m.volunteer_id, 'primary')}
                              className="p-1.5 rounded-lg text-red-600 hover:bg-red-50"
                              title="Remove from team"
                            >
                              <Trash2 className="w-4 h-4" />
                            </button>
                          </div>
                        </div>

                        {/* Mentor pairing & Replace controls */}
                        <div className="flex flex-wrap items-center gap-3 pt-1 text-xs">
                          {m.experience_level === 'beginner' && (
                            <div className="flex items-center gap-2">
                              <span className="font-bold text-slate-600">Assigned Mentor:</span>
                              <select
                                value={m.mentor_volunteer_id || ''}
                                onChange={(e) => handleAssignMentor(m.volunteer_id, e.target.value)}
                                className="rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-xs"
                              >
                                <option value="">No mentor assigned</option>
                                {mentorOptions
                                  .filter((mo) => mo.volunteer_id !== m.volunteer_id)
                                  .map((mo) => (
                                    <option key={mo.volunteer_id} value={mo.volunteer_id}>
                                      {mo.volunteer_name} ({mo.experience_level} • {mo.role_name})
                                    </option>
                                  ))}
                              </select>
                            </div>
                          )}

                          {replaceOptions.length > 0 && (
                            <div className="flex items-center gap-2">
                              <span className="font-bold text-slate-600">Replace:</span>
                              <select
                                defaultValue=""
                                onChange={(e) => {
                                  if (e.target.value) {
                                    handleReplaceMember(m, e.target.value, 'primary');
                                    e.target.value = '';
                                  }
                                }}
                                className="rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-xs"
                              >
                                <option value="">Choose replacement...</option>
                                {replaceOptions.map((c) => (
                                  <option key={c.volunteer_id} value={c.volunteer_id}>
                                    {c.volunteer_name} ({c.match_score}% • {c.experience_level})
                                  </option>
                                ))}
                              </select>
                            </div>
                          )}
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>

            {/* Backup Team */}
            <div className="bg-white rounded-2xl border border-slate-200 p-5 space-y-4">
              <h3 className="text-base font-extrabold text-[#0F2744] flex items-center gap-2">
                <Award className="w-4 h-4 text-[#F28C28]" /> Backup Team ({backupTeam.length})
              </h3>
              {backupTeam.length === 0 ? (
                <div className="text-xs text-slate-500 py-5 text-center bg-slate-50 rounded-xl border border-dashed border-slate-200">
                  No backup volunteers assigned.
                </div>
              ) : (
                <div className="space-y-3">
                  {backupTeam.map((m) => (
                    <div
                      key={`${m.mission_role_id}-${m.volunteer_id}`}
                      className="p-4 rounded-xl bg-slate-50 border border-slate-200 flex flex-col md:flex-row md:items-center justify-between gap-3"
                    >
                      <div>
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="font-extrabold text-sm text-[#0F2744]">{m.volunteer_name}</span>
                          <span className="px-2 py-0.5 rounded-full bg-orange-100 text-[#F28C28] text-[11px] font-bold">
                            {m.match_score}/100
                          </span>
                          <span className="px-2 py-0.5 rounded-full bg-white border border-slate-200 text-slate-700 text-[11px] font-semibold capitalize">
                            {m.experience_level}
                          </span>
                          <span className="px-2 py-0.5 rounded-full bg-slate-200/70 text-slate-700 text-[11px] font-semibold">
                            Role: {m.role_name}
                          </span>
                        </div>
                        <p className="text-xs text-slate-600 mt-1">{m.recommendation_reason}</p>
                      </div>

                      <div className="flex items-center gap-2">
                        <button
                          type="button"
                          onClick={() => handleToggleAssignment(m, 'backup')}
                          className="px-2.5 py-1.5 rounded-lg bg-white hover:bg-emerald-50 border border-slate-200 text-xs font-semibold text-slate-700 flex items-center gap-1"
                        >
                          <ArrowLeftRight className="w-3 h-3" /> Promote to Primary
                        </button>
                        <button
                          type="button"
                          onClick={() => handleRemoveMember(m.volunteer_id, 'backup')}
                          className="p-1.5 rounded-lg text-red-600 hover:bg-red-50"
                          title="Remove from team"
                        >
                          <Trash2 className="w-4 h-4" />
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>

            {/* Beginner-Mentor Pairings */}
            {activePairings.length > 0 && (
              <div className="bg-white rounded-2xl border border-teal-200 bg-teal-50/30 p-5 space-y-3">
                <h3 className="text-sm font-extrabold text-[#0F2744]">Beginner &amp; Mentor Pairings</h3>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                  {activePairings.map((p, idx) => (
                    <div key={idx} className="p-3 rounded-xl bg-white border border-teal-100 text-xs">
                      <span className="font-bold text-[#0F9D8A]">{p.mentor_name}</span>{' '}
                      <span className="text-slate-500">mentors</span>{' '}
                      <span className="font-bold text-[#0F2744]">{p.beginner_name}</span>{' '}
                      <span className="text-slate-400">({p.role_name})</span>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </>
        )
      )}
    </div>
  );
}
