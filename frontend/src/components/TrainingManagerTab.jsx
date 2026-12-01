import React, { useState, useEffect } from 'react';
import { api } from '../api';
import {
  BookOpen,
  Plus,
  CheckCircle2,
  AlertCircle,
  Users,
  Award,
  Send,
} from 'lucide-react';

const SYNTHETIC_TEMPLATES = {
  food_packaging: {
    title: 'Food Packaging & Hygiene Orientation',
    description: 'Safe, hygienic meal kit assembly and distribution workflow.',
    estimated_minutes: 15,
    is_required: true,
    instructions: '1. Wash hands and wear gloves/apron. 2. Pack dry and cooked items separately. 3. Label allergen info clearly.',
    checklist_steps: ['Wear clean apron and food-safe gloves', 'Check expiry/seal on dry rations', 'Pack 10-kit crates for dispatch'],
    safety_guidelines: 'Keep hot food containers above 60°C or sealed; report any damaged packaging immediately.',
    preparation_guidelines: 'Arrive 15 minutes early in comfortable closed-toe shoes.',
    knowledge_check: [
      {
        question: 'What should you do before handling meal kits?',
        options: ['Wash hands and wear food-safe gloves', 'Start packing immediately', 'Leave containers open'],
        correct_index: 0,
      },
    ],
  },
  teaching: {
    title: 'Community Teaching & Math Mentorship Guide',
    description: 'Inclusive, encouraging facilitation for youth literacy and math.',
    estimated_minutes: 20,
    is_required: true,
    instructions: '1. Greet students warmly. 2. Use visual examples for math problems. 3. Encourage questions without judgment.',
    checklist_steps: ['Review worksheet topics', 'Prepare 2 ice-breaker questions', 'Check stationery kits'],
    safety_guidelines: 'Always conduct sessions in open, supervised community spaces.',
    preparation_guidelines: 'Bring a notebook and pen.',
    knowledge_check: [
      {
        question: 'How should you handle a student struggling with a math problem?',
        options: ['Break it into smaller steps and encourage them', 'Skip them', 'Give them the answer without explaining'],
        correct_index: 0,
      },
    ],
  },
  cleanup: {
    title: 'Environmental Cleanup & Waste Sorting',
    description: 'Safe neighbourhood cleanup and dry/wet waste segregation.',
    estimated_minutes: 15,
    is_required: true,
    instructions: '1. Wear heavy-duty gloves. 2. Separate recyclables from organic waste. 3. Never handle unknown sharp or chemical waste.',
    checklist_steps: ['Collect gloves and trash bags', 'Set up dry/wet bins', 'Log bags collected'],
    safety_guidelines: 'Do not pick up broken glass or hazardous materials bare-handed; alert the team leader.',
    preparation_guidelines: 'Carry a reusable water bottle and sun cap.',
    knowledge_check: [],
  },
  event_coord: {
    title: 'Event Coordination & Crowd Flow Basics',
    description: 'Check-in desk management and polite queue guidance.',
    estimated_minutes: 10,
    is_required: false,
    instructions: '1. Set up clear signage. 2. Greet attendees politely. 3. Direct priority/elderly attendees to seating.',
    checklist_steps: ['Verify attendance sheet', 'Place directional signs', 'Test megaphone/mic'],
    safety_guidelines: 'Keep emergency exits unobstructed at all times.',
    preparation_guidelines: 'Keep your phone charged for team coordination.',
    knowledge_check: [],
  },
  donation_sorting: {
    title: 'Donation Sorting & Inventory Check',
    description: 'Categorizing clothing, books, and dry goods by condition and size.',
    estimated_minutes: 15,
    is_required: false,
    instructions: '1. Inspect items for cleanliness. 2. Sort by category and age group. 3. Label boxes clearly.',
    checklist_steps: ['Set up category labels', 'Inspect donated items', 'Update inventory tally'],
    safety_guidelines: 'Lift heavy boxes with bent knees or ask for a two-person lift.',
    preparation_guidelines: 'Wear comfortable attire.',
    knowledge_check: [],
  },
};

export default function TrainingManagerTab({ missions = [], selectedMissionId, onSelectMission }) {
  const [modules, setModules] = useState([]);
  const [readiness, setReadiness] = useState([]);
  const [mentoring, setMentoring] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [successMsg, setSuccessMsg] = useState('');

  // Create form state
  const [showForm, setShowForm] = useState(false);
  const [form, setForm] = useState({
    ...SYNTHETIC_TEMPLATES.food_packaging,
    mission_role_id: '',
  });

  // Mentor assignment state
  const [mentorForm, setMentorForm] = useState({
    mentor_volunteer_id: '',
    beginner_volunteer_id: '',
  });

  const selectedMission = missions.find((m) => m.id === selectedMissionId) || null;

  const loadData = async () => {
    if (!selectedMissionId) return;
    try {
      setLoading(true);
      setError('');
      const [mods, readyRes, mentRes] = await Promise.all([
        api.listOrgTrainingModules(selectedMissionId),
        api.getMissionReadiness(selectedMissionId),
        api.getMissionMentoring(selectedMissionId),
      ]);
      setModules(mods);
      setReadiness(readyRes.volunteers || []);
      setMentoring(mentRes);
    } catch (err) {
      setError(err.message || 'Failed to load training & readiness data.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, [selectedMissionId]);

  const handleApplyTemplate = (key) => {
    const tpl = SYNTHETIC_TEMPLATES[key];
    if (!tpl) return;
    setForm((prev) => ({ ...prev, ...tpl }));
  };

  const handleCreateModule = async (e) => {
    e.preventDefault();
    try {
      setError('');
      await api.createTrainingModule({
        ...form,
        mission_id: selectedMissionId,
        mission_role_id: form.mission_role_id ? Number(form.mission_role_id) : null,
      });
      setSuccessMsg(`Created training module "${form.title}".`);
      setShowForm(false);
      await loadData();
    } catch (err) {
      setError(err.message);
    }
  };

  const handleAssignToConfirmed = async (moduleId, roleId) => {
    const targetVols = readiness
      .filter((v) => !roleId || v.role_id === roleId)
      .map((v) => v.volunteer_id);
    if (targetVols.length === 0) {
      setError('No assigned/selected volunteers found to assign this module to.');
      return;
    }
    try {
      setError('');
      const res = await api.assignTrainingToVolunteers(moduleId, {
        volunteer_ids: [...new Set(targetVols)],
        mission_id: selectedMissionId,
        mission_role_id: roleId || null,
      });
      setSuccessMsg(res.message);
      await loadData();
    } catch (err) {
      setError(err.message);
    }
  };

  const handleVerifyTraining = async (assignmentId) => {
    try {
      setError('');
      const res = await api.verifyTrainingReadiness(assignmentId);
      setSuccessMsg(res.message);
      await loadData();
    } catch (err) {
      setError(err.message);
    }
  };

  const handleAssignMentor = async (e) => {
    e.preventDefault();
    if (!mentorForm.mentor_volunteer_id || !mentorForm.beginner_volunteer_id) return;
    try {
      setError('');
      const res = await api.assignOrReplaceMentor({
        mission_id: selectedMissionId,
        mentor_volunteer_id: Number(mentorForm.mentor_volunteer_id),
        beginner_volunteer_id: Number(mentorForm.beginner_volunteer_id),
      });
      setSuccessMsg(res.message);
      await loadData();
    } catch (err) {
      setError(err.message);
    }
  };

  if (missions.length === 0) {
    return (
      <div className="bg-white rounded-2xl border border-slate-200 p-10 text-center text-sm text-slate-500">
        Create a mission first to manage training and mentoring.
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Top Bar */}
      <div className="bg-white rounded-2xl border border-slate-200 p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <label className="block text-[11px] font-bold text-slate-500 uppercase mb-1">Select Mission</label>
          <select
            value={selectedMissionId || ''}
            onChange={(e) => onSelectMission && onSelectMission(Number(e.target.value))}
            className="rounded-xl border border-slate-200 px-3 py-2 text-sm font-bold text-[#0F2744] bg-slate-50"
          >
            {missions.map((m) => (
              <option key={m.id} value={m.id}>
                {m.title} ({m.date})
              </option>
            ))}
          </select>
        </div>

        <button
          onClick={() => setShowForm(!showForm)}
          className="px-4 py-2.5 rounded-xl bg-[#0F9D8A] hover:bg-[#0C8575] text-white text-xs font-bold flex items-center gap-2 self-start sm:self-auto"
        >
          <Plus className="w-4 h-4" /> {showForm ? 'Close Builder' : 'Create Training Module'}
        </button>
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

      {/* Create Training Module Form */}
      {showForm && (
        <form onSubmit={handleCreateModule} className="bg-white rounded-2xl border border-slate-200 p-6 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3">
            <h3 className="text-base font-extrabold text-[#0F2744]">New Role Training Module</h3>
            <div className="flex flex-wrap gap-1.5">
              {Object.entries({
                food_packaging: 'Food Packaging',
                teaching: 'Teaching',
                cleanup: 'Cleanup',
                event_coord: 'Event Coord',
                donation_sorting: 'Donation Sorting',
              }).map(([k, label]) => (
                <button
                  key={k}
                  type="button"
                  onClick={() => handleApplyTemplate(k)}
                  className="px-2.5 py-1 rounded-lg bg-slate-100 hover:bg-teal-50 text-[11px] font-bold text-slate-700"
                >
                  {label} Template
                </button>
              ))}
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 text-xs">
            <div className="sm:col-span-2">
              <label className="block font-bold text-slate-700 mb-1">Module Title *</label>
              <input
                type="text"
                required
                value={form.title}
                onChange={(e) => setForm({ ...form, title: e.target.value })}
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="block font-bold text-slate-700 mb-1">Target Role (Optional)</label>
              <select
                value={form.mission_role_id}
                onChange={(e) => setForm({ ...form, mission_role_id: e.target.value })}
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
              >
                <option value="">All Roles</option>
                {(selectedMission?.roles || []).map((r) => (
                  <option key={r.id} value={r.id}>{r.role_name}</option>
                ))}
              </select>
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 text-xs">
            <div className="sm:col-span-2">
              <label className="block font-bold text-slate-700 mb-1">Description *</label>
              <input
                type="text"
                required
                value={form.description}
                onChange={(e) => setForm({ ...form, description: e.target.value })}
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
              />
            </div>
            <div className="flex items-end gap-4">
              <div className="flex-1">
                <label className="block font-bold text-slate-700 mb-1">Est. Minutes</label>
                <input
                  type="number"
                  min="1"
                  value={form.estimated_minutes}
                  onChange={(e) => setForm({ ...form, estimated_minutes: parseInt(e.target.value) || 15 })}
                  className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                />
              </div>
              <label className="flex items-center gap-2 pb-2 cursor-pointer font-bold text-slate-700">
                <input
                  type="checkbox"
                  checked={form.is_required}
                  onChange={(e) => setForm({ ...form, is_required: e.target.checked })}
                />
                Required
              </label>
            </div>
          </div>

          <div className="text-xs">
            <label className="block font-bold text-slate-700 mb-1">Instructions *</label>
            <textarea
              rows={3}
              required
              value={form.instructions}
              onChange={(e) => setForm({ ...form, instructions: e.target.value })}
              className="w-full rounded-xl border border-slate-200 p-3 text-sm"
            />
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-xs">
            <div>
              <label className="block font-bold text-slate-700 mb-1">Safety Guidelines</label>
              <textarea
                rows={2}
                value={form.safety_guidelines || ''}
                onChange={(e) => setForm({ ...form, safety_guidelines: e.target.value })}
                className="w-full rounded-xl border border-slate-200 p-2.5 text-sm"
              />
            </div>
            <div>
              <label className="block font-bold text-slate-700 mb-1">Checklist Steps (One per line)</label>
              <textarea
                rows={2}
                value={(form.checklist_steps || []).join('\n')}
                onChange={(e) =>
                  setForm({
                    ...form,
                    checklist_steps: e.target.value.split('\n').map((s) => s.trim()).filter(Boolean),
                  })
                }
                className="w-full rounded-xl border border-slate-200 p-2.5 text-sm"
              />
            </div>
          </div>

          <div className="flex justify-end">
            <button type="submit" className="px-5 py-2 rounded-xl bg-[#0F2744] text-white text-xs font-bold">
              Save Training Module
            </button>
          </div>
        </form>
      )}

      {/* Training Modules List */}
      <div className="bg-white rounded-2xl border border-slate-200 p-5 space-y-4">
        <h3 className="text-base font-extrabold text-[#0F2744] flex items-center gap-2">
          <BookOpen className="w-4 h-4 text-[#0F9D8A]" /> Training Modules ({modules.length})
        </h3>
        {loading ? (
          <div className="text-xs text-slate-500">Loading...</div>
        ) : modules.length === 0 ? (
          <div className="text-xs text-slate-400 italic">No training modules created for this mission yet.</div>
        ) : (
          <div className="space-y-3">
            {modules.map((m) => (
              <div key={m.id} className="p-4 rounded-xl bg-slate-50 border border-slate-200 space-y-3">
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-extrabold text-sm text-[#0F2744]">{m.title}</span>
                      <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${m.is_required ? 'bg-orange-100 text-[#F28C28]' : 'bg-slate-200 text-slate-700'}`}>
                        {m.is_required ? 'Required' : 'Optional'}
                      </span>
                      <span className="text-xs text-slate-500">{m.estimated_minutes} mins</span>
                      {m.role_name && <span className="text-xs text-[#0F9D8A] font-semibold">Role: {m.role_name}</span>}
                    </div>
                    <p className="text-xs text-slate-600 mt-0.5">{m.description}</p>
                  </div>
                  <button
                    onClick={() => handleAssignToConfirmed(m.id, m.mission_role_id)}
                    className="px-3 py-1.5 rounded-lg bg-[#0F2744] hover:bg-[#0A1B30] text-white text-xs font-bold flex items-center gap-1.5 shrink-0"
                  >
                    <Send className="w-3.5 h-3.5 text-[#0F9D8A]" /> Assign to Role Volunteers
                  </button>
                </div>

                {m.assignments && m.assignments.length > 0 && (
                  <div className="flex flex-wrap gap-2 pt-1">
                    {m.assignments.map((a) => (
                      <div key={a.assignment_id} className="px-3 py-1.5 rounded-lg bg-white border border-slate-200 text-xs flex items-center gap-2">
                        <span className="font-bold text-slate-800">{a.volunteer_name}</span>
                        <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold capitalize ${
                          a.status === 'completed' ? 'bg-emerald-100 text-emerald-800' : 'bg-slate-100 text-slate-600'
                        }`}>
                          {a.status.replace('_', ' ')}
                        </span>
                        {a.status === 'completed' && !a.org_verified && (
                          <button
                            onClick={() => handleVerifyTraining(a.assignment_id)}
                            className="text-[11px] font-bold text-[#0F9D8A] hover:underline"
                          >
                            Verify
                          </button>
                        )}
                        {a.org_verified && <span className="text-[10px] font-bold text-emerald-700">Verified</span>}
                      </div>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Volunteer Readiness & Mentor Pairings */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-white rounded-2xl border border-slate-200 p-5 space-y-3">
          <h3 className="text-sm font-extrabold text-[#0F2744] flex items-center gap-2">
            <Users className="w-4 h-4 text-[#0F9D8A]" /> Volunteer Readiness Status
          </h3>
          {readiness.length === 0 ? (
            <div className="text-xs text-slate-400 italic">No assigned volunteers yet.</div>
          ) : (
            <div className="space-y-2">
              {readiness.map((v) => (
                <div key={v.application_id} className="p-3 rounded-xl bg-slate-50 border border-slate-200 flex items-center justify-between gap-2 text-xs">
                  <div>
                    <div className="font-bold text-[#0F2744]">{v.volunteer_name} ({v.experience_level})</div>
                    <div className="text-slate-500">
                      {v.role_name} • {v.assignment_type} • Status: <strong className="capitalize">{v.status.replace('_', ' ')}</strong>
                    </div>
                  </div>
                  <span className={`px-2.5 py-1 rounded-full text-[11px] font-bold capitalize ${
                    v.readiness_status === 'ready'
                      ? 'bg-emerald-100 text-emerald-800'
                      : v.readiness_status === 'pending'
                      ? 'bg-slate-200 text-slate-700'
                      : 'bg-orange-100 text-[#F28C28]'
                  }`}>
                    {v.readiness_status.replace('_', ' ')}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="bg-white rounded-2xl border border-slate-200 p-5 space-y-4">
          <h3 className="text-sm font-extrabold text-[#0F2744] flex items-center gap-2">
            <Award className="w-4 h-4 text-[#F28C28]" /> Mentor &amp; Beginner Pairings
          </h3>
          <form onSubmit={handleAssignMentor} className="grid grid-cols-1 sm:grid-cols-3 gap-2 text-xs">
            <select
              required
              value={mentorForm.mentor_volunteer_id}
              onChange={(e) => setMentorForm({ ...mentorForm, mentor_volunteer_id: e.target.value })}
              className="rounded-lg border border-slate-200 px-2.5 py-1.5"
            >
              <option value="">Select Mentor...</option>
              {readiness.map((v) => (
                <option key={v.volunteer_id} value={v.volunteer_id}>{v.volunteer_name} ({v.experience_level})</option>
              ))}
            </select>
            <select
              required
              value={mentorForm.beginner_volunteer_id}
              onChange={(e) => setMentorForm({ ...mentorForm, beginner_volunteer_id: e.target.value })}
              className="rounded-lg border border-slate-200 px-2.5 py-1.5"
            >
              <option value="">Select Beginner...</option>
              {readiness.map((v) => (
                <option key={v.volunteer_id} value={v.volunteer_id}>{v.volunteer_name} ({v.experience_level})</option>
              ))}
            </select>
            <button type="submit" className="px-3 py-1.5 rounded-lg bg-[#0F9D8A] text-white font-bold">
              Assign / Replace Mentor
            </button>
          </form>

          {mentoring.length === 0 ? (
            <div className="text-xs text-slate-400 italic">No mentor pairings configured for this mission yet.</div>
          ) : (
            <div className="space-y-2">
              {mentoring.map((s) => (
                <div key={s.id} className="p-3 rounded-xl bg-teal-50/40 border border-teal-100 text-xs flex items-center justify-between">
                  <div>
                    <span className="font-bold text-[#0F9D8A]">{s.mentor_name}</span> mentors{' '}
                    <span className="font-bold text-[#0F2744]">{s.beginner_name}</span>
                    {s.guidance_notes && <div className="text-slate-500 mt-0.5">Note: {s.guidance_notes}</div>}
                  </div>
                  <span className="px-2 py-0.5 rounded-full bg-white border border-teal-200 text-[11px] font-bold capitalize">
                    {s.status.replace('_', ' ')}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
