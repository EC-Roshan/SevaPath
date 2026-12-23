import React, { useState, useEffect } from 'react';
import { api } from '../api';
import { useAuth } from '../AuthContext';
import MatchBreakdownBar from './MatchBreakdownBar';
import OrganisationVerificationTab from './OrganisationVerificationTab';
import TeamComposerTab from './TeamComposerTab';
import TrainingManagerTab from './TrainingManagerTab';
import MissionDayTab from './MissionDayTab';
import OrganisationFeedbackImpactTab from './OrganisationFeedbackImpactTab';
import {
  Building2,
  Sparkles,
  Plus,
  Calendar,
  MapPin,
  Users,
  CheckCircle2,
  AlertCircle,
  UserPlus,
  Trash2,
  Save,
  Check,
  ShieldCheck,
  Edit3,
  Clock,
  Send,
  BookOpen,
  ClipboardCheck,
  MessageSquare,
  BarChart3,
} from 'lucide-react';

const SAMPLE_PROMPTS = [
  "We need 10 people for a food distribution drive in Lucknow this Sunday morning",
  "Looking for 5 volunteers for basic math tutoring and digital literacy in Gomti Nagar this Sunday morning",
  "Need 8 volunteers for emergency relief kit packaging and logistics transport in Hazratganj this weekend",
];

function getUpcomingSundayISO() {
  const today = new Date();
  const day = today.getDay(); // 0 = Sun
  const diff = day === 0 ? 7 : 7 - day;
  const nextSun = new Date(today);
  nextSun.setDate(today.getDate() + diff);
  return nextSun.toISOString().slice(0, 10);
}

function getDefaultDeadlineISO(missionDateStr) {
  const d = new Date(missionDateStr);
  if (isNaN(d.getTime())) return new Date().toISOString().slice(0, 10);
  d.setDate(d.getDate() - 1);
  const today = new Date();
  return (d < today ? today : d).toISOString().slice(0, 10);
}

function createEmptyMissionForm() {
  const dateStr = getUpcomingSundayISO();
  return {
    ai_generated: false,
    ai_source: 'manual',
    ai_reviewed: true,
    fallback_reason: null,
    title: '',
    description: '',
    cause: 'Food Relief',
    date: dateStr,
    start_time: '09:00',
    end_time: '13:00',
    time_slot: 'Morning (09:00 - 13:00)',
    application_deadline: getDefaultDeadlineISO(dateStr),
    city: 'Lucknow',
    neighbourhood_name: 'Hazratganj',
    location_lat: 26.8467,
    location_lng: 80.9462,
    roles: [
      {
        role_name: 'Volunteer Assistant',
        required_skills: ['Communication'],
        qualifications: '',
        responsibilities: 'Support on-ground mission coordination.',
        people_needed: 5,
        beginner_friendly: true,
      },
    ],
  };
}

const LIFECYCLE_NEXT_STEPS = {
  draft: ['recruiting', 'cancelled'],
  published: ['recruiting', 'preparing', 'cancelled'],
  recruiting: ['preparing', 'ready', 'cancelled'],
  preparing: ['ready', 'recruiting', 'cancelled'],
  ready: ['in_progress', 'preparing', 'cancelled'],
  in_progress: ['completed', 'cancelled'],
  completed: [],
  cancelled: [],
};

export default function OrganisationDashboard() {
  const { user, refreshUser } = useAuth();
  const [activeTab, setActiveTab] = useState('missions'); // missions | ai_builder | team_composer | verification
  const [missions, setMissions] = useState([]);
  const [selectedMissionId, setSelectedMissionId] = useState(null);
  const [applicantsData, setApplicantsData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [loadingApplicants, setLoadingApplicants] = useState(false);

  const [verificationStatus, setVerificationStatus] = useState(
    user?.profile?.verification_status || 'not_submitted'
  );

  // AI / Manual Builder state
  const [promptText, setPromptText] = useState('');
  const [aiParsing, setAiParsing] = useState(false);
  const [aiMessage, setAiMessage] = useState('');
  const [missionForm, setMissionForm] = useState(null);
  const [editingMissionId, setEditingMissionId] = useState(null);
  const [aiReviewConfirmed, setAiReviewConfirmed] = useState(false);
  const [confirmReconfirmation, setConfirmReconfirmation] = useState(false);
  const [savingMission, setSavingMission] = useState(false);

  // Reschedule modal state
  const [rescheduleModal, setRescheduleModal] = useState(null);
  const [rescheduleForm, setRescheduleForm] = useState({
    date: '',
    time_slot: '',
    start_time: '09:00',
    end_time: '13:00',
    application_deadline: '',
    confirm_volunteer_reconfirmation: false,
  });

  const [feedback, setFeedback] = useState({ type: '', text: '' });

  const loadMissions = async () => {
    try {
      setLoading(true);
      const list = await api.listMissions(true);
      setMissions(list);
      if (list.length > 0 && !selectedMissionId) {
        setSelectedMissionId(list[0].id);
      }
    } catch (err) {
      console.error('Failed to load missions:', err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadMissions();
    setVerificationStatus(user?.profile?.verification_status || 'not_submitted');
  }, [user]);

  const loadApplicants = async (mId) => {
    if (!mId) return;
    try {
      setLoadingApplicants(true);
      const data = await api.getMissionApplicants(mId);
      setApplicantsData(data);
    } catch (err) {
      console.error('Failed to load applicants:', err);
    } finally {
      setLoadingApplicants(false);
    }
  };

  useEffect(() => {
    if (!selectedMissionId) return;
    loadApplicants(selectedMissionId);
    const onFocus = () => loadApplicants(selectedMissionId);
    window.addEventListener('focus', onFocus);
    const timer = setInterval(() => loadApplicants(selectedMissionId), 30000);
    return () => {
      window.removeEventListener('focus', onFocus);
      clearInterval(timer);
    };
  }, [selectedMissionId]);

  const selectedMissionObj = missions.find((m) => m.id === selectedMissionId) || null;
  const isVerified = verificationStatus === 'verified';

  const handleAIGenerate = async (textToUse) => {
    const text = textToUse || promptText;
    if (!text.trim()) {
      setFeedback({ type: 'error', text: 'Please enter a mission description in plain language.' });
      return;
    }
    try {
      setAiParsing(true);
      setAiMessage('');
      setFeedback({ type: '', text: '' });
      const structured = await api.aiParseMission(text);
      const isGemini = structured.ai_source === 'gemini' || structured.ai_generated === true;
      setMissionForm({
        ...createEmptyMissionForm(),
        ...structured,
        ai_generated: isGemini,
        ai_source: isGemini ? 'gemini' : 'fallback',
        ai_reviewed: !isGemini,
      });
      setEditingMissionId(null);
      setAiReviewConfirmed(!isGemini);
      if (isGemini) {
        setAiMessage(
          'Gemini AI generated a structured mission draft. Please review the dates, location, and role requirements before publishing.'
        );
      } else {
        setAiMessage(
          structured.fallback_reason ||
            'Gemini AI is unavailable; loaded a clean manual fallback template with upcoming dates.'
        );
      }
    } catch (err) {
      console.warn('AI Parsing failed, falling back to dynamic empty form:', err);
      setMissionForm({
        ...createEmptyMissionForm(),
        ai_source: 'fallback',
        fallback_reason: 'AI service unavailable. Loaded manual fallback template.',
      });
      setEditingMissionId(null);
      setAiReviewConfirmed(true);
      setAiMessage('AI call unavailable. Loaded manual editable form with dynamic upcoming date.');
    } finally {
      setAiParsing(false);
    }
  };

  const handleOpenManualBuilder = () => {
    setEditingMissionId(null);
    setMissionForm(createEmptyMissionForm());
    setAiReviewConfirmed(true);
    setConfirmReconfirmation(false);
    setAiMessage('');
    setActiveTab('ai_builder');
  };

  const handleOpenEditMission = (mission) => {
    setEditingMissionId(mission.id);
    setMissionForm({
      ...mission,
      roles: (mission.roles || []).map((r) => ({ ...r })),
    });
    setAiReviewConfirmed(true);
    setConfirmReconfirmation(false);
    setAiMessage('');
    setActiveTab('ai_builder');
  };

  const handleSaveMission = async (targetStatus = 'recruiting') => {
    if (!missionForm) return;
    setFeedback({ type: '', text: '' });

    if (missionForm.ai_generated && targetStatus !== 'draft' && !aiReviewConfirmed) {
      setFeedback({
        type: 'error',
        text: 'Please check the review confirmation box verifying AI-generated dates, locations, and roles before publishing.',
      });
      return;
    }

    try {
      setSavingMission(true);
      if (editingMissionId) {
        const updated = await api.updateMission(editingMissionId, {
          ...missionForm,
          ai_reviewed: aiReviewConfirmed,
          confirm_volunteer_reconfirmation: confirmReconfirmation,
        });
        setFeedback({ type: 'success', text: `Mission "${updated.title}" updated successfully!` });
        setMissionForm(null);
        setEditingMissionId(null);
        await loadMissions();
        setSelectedMissionId(updated.id);
        await loadApplicants(updated.id);
        setActiveTab('missions');
      } else {
        const payload = {
          ...missionForm,
          status: targetStatus,
          ai_generated: Boolean(missionForm.ai_generated),
          ai_reviewed: Boolean(aiReviewConfirmed),
        };
        const res = await api.createMission(payload);
        setFeedback({
          type: 'success',
          text:
            targetStatus === 'draft'
              ? `Mission "${res.title}" saved as Draft.`
              : `Mission "${res.title}" published and open for volunteers!`,
        });
        setMissionForm(null);
        setPromptText('');
        await loadMissions();
        setSelectedMissionId(res.id);
        setActiveTab('missions');
      }
    } catch (err) {
      setFeedback({ type: 'error', text: err.message });
    } finally {
      setSavingMission(false);
    }
  };

  const handlePublishDraft = async (missionId) => {
    try {
      setFeedback({ type: '', text: '' });
      const res = await api.publishMission(missionId);
      setFeedback({ type: 'success', text: `Mission "${res.title}" is now published and recruiting!` });
      await loadMissions();
      await loadApplicants(missionId);
    } catch (err) {
      setFeedback({ type: 'error', text: err.message });
    }
  };

  const handleTransitionStatus = async (missionId, newStatus) => {
    let reason = null;
    if (newStatus === 'cancelled') {
      reason = window.prompt('Optional cancellation reason for records:') || 'Cancelled by organisation';
    }
    try {
      setFeedback({ type: '', text: '' });
      const res = await api.transitionMissionStatus(missionId, newStatus, reason);
      setFeedback({ type: 'success', text: `Mission status updated to "${res.status.replace('_', ' ')}".` });
      await loadMissions();
      await loadApplicants(missionId);
    } catch (err) {
      setFeedback({ type: 'error', text: err.message });
    }
  };

  const handleRescheduleSubmit = async (e) => {
    e.preventDefault();
    if (!rescheduleModal) return;
    try {
      setFeedback({ type: '', text: '' });
      const res = await api.rescheduleMission(rescheduleModal.id, rescheduleForm);
      setFeedback({ type: 'success', text: `Mission "${res.title}" rescheduled to ${res.date}.` });
      setRescheduleModal(null);
      await loadMissions();
      await loadApplicants(res.id);
    } catch (err) {
      setFeedback({ type: 'error', text: err.message });
    }
  };

  const handleUpdateStatus = async (applicationId, newStatus) => {
    try {
      setFeedback({ type: '', text: '' });
      await api.updateApplicationStatus(applicationId, newStatus);
      await loadApplicants(selectedMissionId);
    } catch (err) {
      setFeedback({ type: 'error', text: err.message });
    }
  };

  const handleInvite = async (volunteerId, roleId) => {
    try {
      setFeedback({ type: '', text: '' });
      const res = await api.inviteVolunteer(volunteerId, roleId);
      setFeedback({ type: 'success', text: res.message });
      await loadApplicants(selectedMissionId);
    } catch (err) {
      setFeedback({ type: 'error', text: err.message });
    }
  };

  const getMissionStatusBadge = (status) => {
    const map = {
      draft: 'bg-slate-100 text-slate-700 border-slate-200',
      published: 'bg-sky-100 text-sky-800 border-sky-200',
      recruiting: 'bg-teal-100 text-[#0F9D8A] border-teal-200',
      preparing: 'bg-indigo-100 text-indigo-800 border-indigo-200',
      ready: 'bg-emerald-100 text-emerald-800 border-emerald-200',
      in_progress: 'bg-orange-100 text-[#F28C28] border-orange-200',
      completed: 'bg-emerald-200 text-emerald-900 border-emerald-300',
      cancelled: 'bg-red-100 text-red-700 border-red-200',
    };
    const cls = map[status] || 'bg-slate-100 text-slate-600 border-slate-200';
    return (
      <span className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-[11px] font-bold border capitalize ${cls}`}>
        {(status || 'published').replace('_', ' ')}
      </span>
    );
  };

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
      {/* Header Banner */}
      <div className="bg-[#0F2744] rounded-2xl p-6 sm:p-8 text-white mb-6 shadow-sm">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div>
            <div className="flex flex-wrap items-center gap-2 mb-1">
              <span className="px-2.5 py-0.5 rounded-full bg-teal-500/20 text-[#0F9D8A] border border-teal-500/30 text-xs font-semibold">
                Organisation Portal
              </span>
              {isVerified ? (
                <span className="px-2.5 py-0.5 rounded-full bg-emerald-500/20 text-emerald-300 border border-emerald-400/30 text-xs font-bold flex items-center gap-1">
                  <CheckCircle2 className="w-3.5 h-3.5" /> Verified NGO
                </span>
              ) : (
                <span className="px-2.5 py-0.5 rounded-full bg-orange-500/20 text-amber-200 border border-orange-400/30 text-xs font-bold flex items-center gap-1">
                  <Clock className="w-3.5 h-3.5" /> Verification: {verificationStatus.replace('_', ' ')}
                </span>
              )}
              <span className="text-slate-300 text-xs font-medium">
                {user?.profile?.org_name || 'Community Organisation'} • {user?.profile?.location_city || 'Lucknow'}
              </span>
            </div>
            <h1 className="text-2xl sm:text-3xl font-extrabold tracking-tight">
              Mission Command &amp; Volunteer Selection
            </h1>
            <p className="text-slate-300 text-sm mt-1 max-w-2xl">
              Manage mission lifecycles, draft with Gemini AI, compose balanced teams, and track NGO verification.
            </p>
          </div>

          <div className="flex flex-wrap gap-2">
            <button
              onClick={handleOpenManualBuilder}
              className="px-4 py-2.5 rounded-xl bg-white/10 hover:bg-white/20 text-white font-bold text-xs border border-white/20 flex items-center gap-1.5 transition-all"
            >
              <Plus className="w-4 h-4" /> Manual Mission
            </button>
            <button
              onClick={() => {
                setEditingMissionId(null);
                setActiveTab('ai_builder');
                if (!missionForm) {
                  setPromptText(SAMPLE_PROMPTS[0]);
                }
              }}
              className="px-5 py-2.5 rounded-xl bg-[#0F9D8A] hover:bg-[#0C8575] text-white font-bold text-xs sm:text-sm flex items-center gap-2 shadow-md transition-all"
            >
              <Sparkles className="w-4 h-4 text-amber-200" />
              AI Mission Builder
            </button>
          </div>
        </div>
      </div>

      {/* Unverified NGO Warning Banner */}
      {!isVerified && (
        <div className="mb-6 p-4 rounded-2xl bg-orange-50 border border-orange-200 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="flex items-start gap-2.5 text-xs text-orange-900">
            <AlertCircle className="w-4 h-4 text-[#F28C28] shrink-0 mt-0.5" />
            <div>
              <strong>Verification Required to Publish Missions:</strong> Your organisation status is currently{' '}
              <span className="font-bold capitalize">{verificationStatus.replace('_', ' ')}</span>. You may create and save mission drafts, but only verified organisations can publish missions to volunteers.
            </div>
          </div>
          <button
            onClick={() => setActiveTab('verification')}
            className="px-3.5 py-2 rounded-xl bg-[#F28C28] hover:bg-[#d97719] text-white text-xs font-bold shrink-0"
          >
            {verificationStatus === 'not_submitted' ? 'Verify NGO Now' : 'View Verification'}
          </button>
        </div>
      )}

      {/* Global Feedback Banner */}
      {feedback.text && (
        <div
          className={`mb-6 p-4 rounded-xl border text-sm flex items-center justify-between ${
            feedback.type === 'error'
              ? 'bg-red-50 border-red-200 text-red-700'
              : 'bg-emerald-50 border-emerald-200 text-emerald-800'
          }`}
        >
          <span className="flex items-center gap-2">
            {feedback.type === 'error' ? <AlertCircle className="w-4 h-4 shrink-0" /> : <CheckCircle2 className="w-4 h-4 shrink-0" />}
            {feedback.text}
          </span>
          <button onClick={() => setFeedback({ type: '', text: '' })} className="text-xs font-bold">
            Dismiss
          </button>
        </div>
      )}

      {/* Navigation Tabs */}
      <div className="flex border-b border-slate-200 mb-6 gap-2 sm:gap-4 overflow-x-auto">
        <button
          onClick={() => setActiveTab('missions')}
          className={`pb-3 px-3 text-sm font-bold flex items-center gap-2 border-b-2 transition-all whitespace-nowrap ${
            activeTab === 'missions'
              ? 'border-[#0F9D8A] text-[#0F2744]'
              : 'border-transparent text-slate-500 hover:text-slate-800'
          }`}
        >
          <Users className="w-4 h-4 text-[#0F2744]" />
          Missions &amp; Applicants
          <span className="px-2 py-0.5 rounded-full text-xs bg-slate-100 text-slate-700 font-bold border border-slate-200">
            {missions.length}
          </span>
        </button>

        <button
          onClick={() => setActiveTab('ai_builder')}
          className={`pb-3 px-3 text-sm font-bold flex items-center gap-2 border-b-2 transition-all whitespace-nowrap ${
            activeTab === 'ai_builder'
              ? 'border-[#0F9D8A] text-[#0F2744]'
              : 'border-transparent text-slate-500 hover:text-slate-800'
          }`}
        >
          <Sparkles className="w-4 h-4 text-[#0F9D8A]" />
          {editingMissionId ? 'Edit Mission' : 'AI / Manual Builder'}
        </button>

        <button
          onClick={() => setActiveTab('team_composer')}
          className={`pb-3 px-3 text-sm font-bold flex items-center gap-2 border-b-2 transition-all whitespace-nowrap ${
            activeTab === 'team_composer'
              ? 'border-[#0F9D8A] text-[#0F2744]'
              : 'border-transparent text-slate-500 hover:text-slate-800'
          }`}
        >
          <Users className="w-4 h-4 text-[#F28C28]" />
          Smart Team Composer
        </button>

        <button
          onClick={() => setActiveTab('training')}
          className={`pb-3 px-3 text-sm font-bold flex items-center gap-2 border-b-2 transition-all whitespace-nowrap ${
            activeTab === 'training'
              ? 'border-[#0F9D8A] text-[#0F2744]'
              : 'border-transparent text-slate-500 hover:text-slate-800'
          }`}
        >
          <BookOpen className="w-4 h-4 text-[#0F9D8A]" />
          Training &amp; Readiness
        </button>

        <button
          onClick={() => setActiveTab('mission_day')}
          className={`pb-3 px-3 text-sm font-bold flex items-center gap-2 border-b-2 transition-all whitespace-nowrap ${
            activeTab === 'mission_day'
              ? 'border-[#0F9D8A] text-[#0F2744]'
              : 'border-transparent text-slate-500 hover:text-slate-800'
          }`}
        >
          <ClipboardCheck className="w-4 h-4 text-[#0F2744]" />
          Backup &amp; Mission Day
        </button>

        <button
          onClick={() => setActiveTab('feedback')}
          className={`pb-3 px-3 text-sm font-bold flex items-center gap-2 border-b-2 transition-all whitespace-nowrap ${
            activeTab === 'feedback'
              ? 'border-[#0F9D8A] text-[#0F2744]'
              : 'border-transparent text-slate-500 hover:text-slate-800'
          }`}
        >
          <MessageSquare className="w-4 h-4 text-[#0F9D8A]" />
          Evaluations &amp; Feedback
        </button>

        <button
          onClick={() => setActiveTab('impact')}
          className={`pb-3 px-3 text-sm font-bold flex items-center gap-2 border-b-2 transition-all whitespace-nowrap ${
            activeTab === 'impact'
              ? 'border-[#0F9D8A] text-[#0F2744]'
              : 'border-transparent text-slate-500 hover:text-slate-800'
          }`}
        >
          <BarChart3 className="w-4 h-4 text-[#F28C28]" />
          Impact &amp; Reports
        </button>

        <button
          onClick={() => setActiveTab('verification')}
          className={`pb-3 px-3 text-sm font-bold flex items-center gap-2 border-b-2 transition-all whitespace-nowrap ${
            activeTab === 'verification'
              ? 'border-[#0F9D8A] text-[#0F2744]'
              : 'border-transparent text-slate-500 hover:text-slate-800'
          }`}
        >
          <ShieldCheck className="w-4 h-4 text-emerald-600" />
          NGO Verification
        </button>
      </div>

      {/* TAB 1: MISSIONS & APPLICANTS */}
      {activeTab === 'missions' && (
        <div className="space-y-6">
          {loading ? (
            <div className="py-12 text-center text-slate-500">Loading missions...</div>
          ) : missions.length === 0 ? (
            <div className="p-12 text-center bg-white rounded-2xl border border-slate-200">
              <Building2 className="w-8 h-8 text-slate-400 mx-auto mb-2" />
              <h3 className="text-base font-bold text-slate-800">No missions created yet</h3>
              <p className="text-sm text-slate-500 mt-1 max-w-sm mx-auto">
                Use the AI Mission Builder or Manual Form to draft your first community mission!
              </p>
              <button
                onClick={() => setActiveTab('ai_builder')}
                className="mt-4 px-4 py-2 bg-[#0F9D8A] text-white rounded-xl text-xs font-bold"
              >
                Open Mission Builder
              </button>
            </div>
          ) : (
            <div className="grid grid-cols-1 lg:grid-cols-4 gap-6">
              {/* Mission Selector Sidebar */}
              <div className="lg:col-span-1 space-y-3">
                <h3 className="text-xs font-bold uppercase text-slate-400 tracking-wider">Your Missions</h3>
                <div className="space-y-2">
                  {missions.map((m) => {
                    const isSelected = m.id === selectedMissionId;
                    return (
                      <button
                        key={m.id}
                        onClick={() => setSelectedMissionId(m.id)}
                        className={`w-full text-left p-4 rounded-xl border transition-all ${
                          isSelected
                            ? 'bg-[#0F2744] text-white border-[#0F2744] shadow-sm'
                            : 'bg-white text-slate-800 border-slate-200 hover:border-slate-300'
                        }`}
                      >
                        <div className="flex items-center justify-between text-xs mb-1.5 gap-1">
                          <span
                            className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${
                              isSelected ? 'bg-teal-500/30 text-teal-200' : 'bg-teal-50 text-[#0F9D8A]'
                            }`}
                          >
                            {m.cause}
                          </span>
                          {getMissionStatusBadge(m.status)}
                        </div>
                        <h4 className="text-sm font-bold truncate">{m.title}</h4>
                        <div className={`text-xs mt-1 truncate ${isSelected ? 'text-slate-300' : 'text-slate-500'}`}>
                          {m.date} • {m.neighbourhood_name}
                        </div>
                      </button>
                    );
                  })}
                </div>
              </div>

              {/* Main Mission Details & Applicants View */}
              <div className="lg:col-span-3 space-y-6">
                {loadingApplicants ? (
                  <div className="py-12 text-center text-slate-500">Loading applicant rankings...</div>
                ) : !applicantsData ? (
                  <div className="py-12 text-center text-slate-400">Select a mission to view details &amp; applicants.</div>
                ) : (
                  <div className="space-y-6">
                    {/* Mission Header & Lifecycle Controls */}
                    <div className="bg-white p-6 rounded-2xl border border-slate-200 shadow-2xs space-y-4">
                      <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-3 border-b border-slate-100 pb-4">
                        <div>
                          <div className="flex flex-wrap items-center gap-2 mb-1">
                            <span className="text-xs font-bold px-2.5 py-0.5 rounded-full bg-teal-50 text-[#0F9D8A] border border-teal-200">
                              {applicantsData.cause}
                            </span>
                            {getMissionStatusBadge(applicantsData.status)}
                            {selectedMissionObj?.ai_generated && (
                              <span className="text-[11px] font-bold px-2 py-0.5 rounded-full bg-indigo-50 text-indigo-700 border border-indigo-200">
                                AI Drafted
                              </span>
                            )}
                            {selectedMissionObj?.needs_reconfirmation && (
                              <span className="text-[11px] font-bold px-2 py-0.5 rounded-full bg-orange-100 text-[#F28C28] border border-orange-200">
                                Reconfirmation Flagged
                              </span>
                            )}
                          </div>
                          <h2 className="text-2xl font-extrabold text-[#0F2744]">{applicantsData.title}</h2>
                          {selectedMissionObj?.description && (
                            <p className="text-xs text-slate-600 mt-1">{selectedMissionObj.description}</p>
                          )}
                        </div>
                        <div className="text-xs font-medium text-slate-600 space-y-1 text-left sm:text-right shrink-0">
                          <div className="flex items-center sm:justify-end gap-1">
                            <Calendar className="w-3.5 h-3.5 text-[#0F9D8A]" />
                            <span>{applicantsData.date} ({applicantsData.time_slot})</span>
                          </div>
                          <div className="flex items-center sm:justify-end gap-1 text-slate-500">
                            <MapPin className="w-3.5 h-3.5 text-[#F28C28]" />
                            <span>{applicantsData.location}</span>
                          </div>
                          {selectedMissionObj?.application_deadline && (
                            <div className="text-[11px] text-slate-500">
                              Deadline: <strong>{selectedMissionObj.application_deadline}</strong>
                            </div>
                          )}
                        </div>
                      </div>

                      {/* Lifecycle Action Bar */}
                      {selectedMissionObj && (
                        <div className="flex flex-wrap items-center justify-between gap-2 bg-slate-50 p-3 rounded-xl border border-slate-200">
                          <div className="flex flex-wrap items-center gap-2">
                            {selectedMissionObj.status === 'draft' && (
                              <button
                                onClick={() => handlePublishDraft(selectedMissionObj.id)}
                                disabled={!isVerified}
                                title={!isVerified ? 'Verify NGO before publishing' : ''}
                                className="px-3 py-1.5 rounded-lg bg-[#0F9D8A] hover:bg-[#0C8575] disabled:opacity-40 text-white text-xs font-bold flex items-center gap-1"
                              >
                                <Send className="w-3.5 h-3.5" /> Publish Mission
                              </button>
                            )}
                            {selectedMissionObj.status !== 'completed' && selectedMissionObj.status !== 'cancelled' && (
                              <>
                                <button
                                  onClick={() => handleOpenEditMission(selectedMissionObj)}
                                  className="px-3 py-1.5 rounded-lg bg-white hover:bg-slate-100 border border-slate-200 text-xs font-bold text-[#0F2744] flex items-center gap-1"
                                >
                                  <Edit3 className="w-3.5 h-3.5" /> Edit
                                </button>
                                <button
                                  onClick={() => {
                                    setRescheduleModal(selectedMissionObj);
                                    setRescheduleForm({
                                      date: selectedMissionObj.date,
                                      time_slot: selectedMissionObj.time_slot,
                                      start_time: selectedMissionObj.start_time || '09:00',
                                      end_time: selectedMissionObj.end_time || '13:00',
                                      application_deadline: selectedMissionObj.application_deadline || selectedMissionObj.date,
                                      confirm_volunteer_reconfirmation: false,
                                    });
                                  }}
                                  className="px-3 py-1.5 rounded-lg bg-white hover:bg-slate-100 border border-slate-200 text-xs font-bold text-[#0F2744] flex items-center gap-1"
                                >
                                  <Calendar className="w-3.5 h-3.5" /> Reschedule
                                </button>
                              </>
                            )}
                            <button
                              onClick={() => setActiveTab('team_composer')}
                              className="px-3 py-1.5 rounded-lg bg-[#0F2744] hover:bg-[#0A1B30] text-white text-xs font-bold flex items-center gap-1"
                            >
                              <Sparkles className="w-3.5 h-3.5 text-[#0F9D8A]" /> Compose Team
                            </button>
                          </div>

                          {/* Status Transitions */}
                          <div className="flex flex-wrap items-center gap-1.5">
                            {(LIFECYCLE_NEXT_STEPS[selectedMissionObj.status] || [])
                              .filter((s) => !(selectedMissionObj.status === 'draft' && s === 'recruiting'))
                              .map((nextStatus) => (
                                <button
                                  key={nextStatus}
                                  onClick={() => handleTransitionStatus(selectedMissionObj.id, nextStatus)}
                                  className={`px-2.5 py-1.5 rounded-lg text-xs font-bold capitalize border transition-colors ${
                                    nextStatus === 'cancelled'
                                      ? 'bg-red-50 hover:bg-red-100 text-red-700 border-red-200'
                                      : 'bg-teal-50 hover:bg-teal-100 text-[#0F9D8A] border-teal-200'
                                  }`}
                                >
                                  Mark {nextStatus.replace('_', ' ')}
                                </button>
                              ))}
                          </div>
                        </div>
                      )}

                      {/* Per-Role Applicants & Capacity */}
                      <div className="space-y-8 pt-2">
                        {applicantsData.roles.map((role) => (
                          <div key={role.role_id} className="space-y-4">
                            <div className="flex flex-wrap items-center justify-between gap-2 bg-slate-50 p-3.5 rounded-xl border border-slate-200">
                              <div>
                                <div className="flex flex-wrap items-center gap-2">
                                  <h3 className="text-base font-extrabold text-[#0F2744]">{role.role_name}</h3>
                                  {role.beginner_friendly && (
                                    <span className="px-2 py-0.5 rounded-full text-[11px] font-bold bg-emerald-50 text-emerald-800 border border-emerald-200">
                                      Beginner Friendly
                                    </span>
                                  )}
                                </div>
                                <div className="text-xs text-slate-500 mt-0.5">
                                  Skills: {role.required_skills?.join(', ') || 'None'} • Target: {role.people_needed} primary
                                </div>
                              </div>

                              <div className="flex flex-wrap items-center gap-2 text-xs">
                                <span className="font-bold px-2.5 py-1 rounded-lg bg-emerald-50 text-emerald-800 border border-emerald-200">
                                  Primary: {role.primary_selected_count} / {role.people_needed}
                                </span>
                                <span
                                  className={`font-bold px-2.5 py-1 rounded-lg border ${
                                    role.remaining_positions > 0
                                      ? 'bg-sky-50 text-sky-800 border-sky-200'
                                      : 'bg-slate-200 text-slate-700 border-slate-300'
                                  }`}
                                >
                                  Remaining: {role.remaining_positions}
                                </span>
                                <span className="font-bold px-2.5 py-1 rounded-lg bg-orange-50 text-[#F28C28] border border-orange-200">
                                  Backup: {role.backup_selected_count}
                                </span>
                              </div>
                            </div>

                            {role.applicants.length === 0 ? (
                              <div className="p-4 bg-slate-50/50 rounded-xl border border-dashed border-slate-200 text-center text-xs text-slate-500">
                                No direct applications for this role yet. See top-matched eligible volunteers below to invite them.
                              </div>
                            ) : (
                              <div className="space-y-3">
                                {role.applicants.map((applicant) => {
                                  const score = applicant.match_score;
                                  const isFullForNewPrimary =
                                    role.remaining_positions === 0 && applicant.status !== 'selected_primary';
                                  return (
                                    <div
                                      key={applicant.application_id}
                                      className="bg-white p-4 rounded-xl border border-slate-200 shadow-2xs space-y-3"
                                    >
                                      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                                        <div>
                                          <div className="flex items-center gap-2">
                                            <span className="font-extrabold text-sm text-[#0F2744]">{applicant.name}</span>
                                            <span className="text-xs text-slate-400">({applicant.age} yrs)</span>
                                            <span className="text-[11px] px-2 py-0.5 rounded bg-slate-100 text-slate-700 font-semibold capitalize">
                                              {applicant.experience_level}
                                            </span>
                                          </div>
                                          <div className="text-xs text-slate-500 mt-0.5">
                                            {applicant.neighbourhood_name} • Skills: {applicant.skills?.join(', ') || 'None'}
                                          </div>
                                          {applicant.schedule_conflict && (
                                            <div className="text-[11px] text-red-600 font-semibold mt-1">
                                              {applicant.schedule_conflict}
                                            </div>
                                          )}
                                        </div>

                                        <div className="flex items-center gap-3">
                                          <div className="text-right">
                                            <div className="text-lg font-black text-[#0F9D8A] leading-none">{score}</div>
                                            <div className="text-[10px] font-bold text-slate-400 uppercase">Score / 100</div>
                                          </div>

                                          <div className="flex items-center gap-1 bg-slate-100 p-1 rounded-xl">
                                            <button
                                              onClick={() => handleUpdateStatus(applicant.application_id, 'selected_primary')}
                                              disabled={isFullForNewPrimary}
                                              title={isFullForNewPrimary ? 'Role primary capacity full' : ''}
                                              className={`px-2.5 py-1 text-xs font-bold rounded-lg transition-all disabled:opacity-40 ${
                                                applicant.status === 'selected_primary'
                                                  ? 'bg-emerald-600 text-white shadow-xs'
                                                  : 'text-slate-600 hover:text-emerald-700'
                                              }`}
                                            >
                                              Primary
                                            </button>
                                            <button
                                              onClick={() => handleUpdateStatus(applicant.application_id, 'selected_backup')}
                                              className={`px-2.5 py-1 text-xs font-bold rounded-lg transition-all ${
                                                applicant.status === 'selected_backup'
                                                  ? 'bg-[#F28C28] text-white shadow-xs'
                                                  : 'text-slate-600 hover:text-[#F28C28]'
                                              }`}
                                            >
                                              Backup
                                            </button>
                                            <button
                                              onClick={() => handleUpdateStatus(applicant.application_id, 'not_selected')}
                                              className={`px-2.5 py-1 text-xs font-bold rounded-lg transition-all ${
                                                applicant.status === 'not_selected'
                                                  ? 'bg-slate-700 text-white shadow-xs'
                                                  : 'text-slate-400 hover:text-red-600'
                                              }`}
                                            >
                                              Reject
                                            </button>
                                          </div>
                                        </div>
                                      </div>

                                      <div className="pt-2 border-t border-slate-100">
                                        <MatchBreakdownBar
                                          breakdown={applicant.breakdown}
                                          totalScore={score}
                                          reliability={applicant.reliability}
                                          verifiedEvidence={applicant.verified_evidence}
                                          rankingScore={applicant.ranking_score}
                                        />
                                      </div>
                                    </div>
                                  );
                                })}
                              </div>
                            )}

                            {/* Top Matched Non-Applicants */}
                            <div className="mt-4 pt-4 border-t border-slate-100">
                              <div className="flex items-center justify-between mb-2">
                                <h4 className="text-xs font-bold text-slate-700 flex items-center gap-1">
                                  <Sparkles className="w-3.5 h-3.5 text-[#0F9D8A]" />
                                  Top Matched Eligible Volunteers (Haven&apos;t Applied Yet)
                                </h4>
                              </div>

                              {role.matched_non_applicants?.length === 0 ? (
                                <div className="text-xs text-slate-400 italic">No additional eligible, non-conflicted matches in database.</div>
                              ) : (
                                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                                  {role.matched_non_applicants.map((candidate) => (
                                    <div
                                      key={candidate.volunteer_id}
                                      className="p-3 bg-slate-50 rounded-xl border border-slate-200 flex items-center justify-between gap-2"
                                    >
                                      <div>
                                        <div className="flex items-center gap-1.5">
                                          <span className="text-xs font-bold text-slate-800">{candidate.name}</span>
                                          <span className="text-[10px] px-1.5 py-0.5 rounded bg-teal-50 text-[#0F9D8A] font-bold">
                                            {candidate.match_score} pts
                                          </span>
                                        </div>
                                        <div className="text-[11px] text-slate-500">
                                          {candidate.neighbourhood_name} ({candidate.distance_km}km) • {candidate.experience_level}
                                        </div>
                                      </div>

                                      <button
                                        onClick={() => handleInvite(candidate.volunteer_id, role.role_id)}
                                        className="px-2.5 py-1.5 rounded-lg bg-[#0F2744] hover:bg-[#0A1B30] text-white text-[11px] font-bold flex items-center gap-1 shrink-0 transition-colors shadow-2xs"
                                      >
                                        <UserPlus className="w-3 h-3 text-[#0F9D8A]" /> Invite
                                      </button>
                                    </div>
                                  ))}
                                </div>
                              )}
                            </div>
                          </div>
                        ))}
                      </div>
                    </div>
                  </div>
                )}
              </div>
            </div>
          )}
        </div>
      )}

      {/* TAB 2: AI / MANUAL MISSION BUILDER */}
      {activeTab === 'ai_builder' && (
        <div className="space-y-6 max-w-4xl mx-auto">
          {!editingMissionId && (
            <div className="bg-white p-6 sm:p-8 rounded-2xl border border-slate-200 shadow-sm">
              <div className="flex items-center justify-between border-b border-slate-100 pb-4 mb-4">
                <div>
                  <h2 className="text-xl font-bold text-[#0F2744] flex items-center gap-2">
                    <Sparkles className="w-5 h-5 text-[#0F9D8A]" /> AI Mission Builder
                  </h2>
                  <p className="text-sm text-slate-500">
                    Describe your mission in plain language or start with a manual draft.
                  </p>
                </div>
                <button
                  type="button"
                  onClick={handleOpenManualBuilder}
                  className="px-3 py-1.5 rounded-xl bg-slate-100 hover:bg-slate-200 text-xs font-bold text-[#0F2744]"
                >
                  Start Manual Draft
                </button>
              </div>

              <div className="space-y-3">
                <textarea
                  rows="3"
                  value={promptText}
                  onChange={(e) => setPromptText(e.target.value)}
                  placeholder="e.g. We need 10 people for a food distribution drive in Lucknow this Sunday morning"
                  className="w-full p-3.5 text-sm rounded-xl border border-slate-300 focus:outline-none focus:border-[#0F9D8A]"
                />

                <div className="flex flex-wrap gap-1.5">
                  {SAMPLE_PROMPTS.map((sp, idx) => (
                    <button
                      key={idx}
                      type="button"
                      onClick={() => {
                        setPromptText(sp);
                        handleAIGenerate(sp);
                      }}
                      className="text-xs px-2.5 py-1 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-700 font-medium text-left truncate max-w-md"
                    >
                      &quot;{sp}&quot;
                    </button>
                  ))}
                </div>

                <div className="flex justify-end pt-2">
                  <button
                    type="button"
                    disabled={aiParsing}
                    onClick={() => handleAIGenerate()}
                    className="px-6 py-2.5 rounded-xl bg-[#0F9D8A] hover:bg-[#0C8575] text-white font-bold text-sm shadow-md flex items-center gap-2 transition-all disabled:opacity-50"
                  >
                    <Sparkles className="w-4 h-4 text-amber-200" />
                    {aiParsing ? 'Gemini AI is Structuring...' : 'Generate with Gemini'}
                  </button>
                </div>
              </div>
            </div>
          )}

          {aiMessage && (
            <div
              className={`p-4 rounded-xl border text-xs font-semibold flex items-center justify-between gap-2 ${
                missionForm?.ai_source === 'gemini'
                  ? 'bg-teal-50 border-teal-200 text-[#0F2744]'
                  : 'bg-orange-50 border-orange-200 text-orange-900'
              }`}
            >
              <span className="flex items-center gap-2">
                <Check className="w-4 h-4 text-[#0F9D8A]" /> {aiMessage}
              </span>
              <span className="px-2.5 py-0.5 rounded-full text-[10px] font-bold uppercase bg-white border border-slate-200">
                {missionForm?.ai_source === 'gemini' ? 'Gemini AI Draft' : 'Fallback Template'}
              </span>
            </div>
          )}

          {missionForm && (
            <div className="bg-white p-6 sm:p-8 rounded-2xl border border-slate-200 shadow-sm space-y-6">
              <div className="border-b border-slate-100 pb-3 flex items-center justify-between">
                <div>
                  <h3 className="text-lg font-bold text-[#0F2744]">
                    {editingMissionId ? 'Edit Mission Details' : 'Review & Edit Structured Mission'}
                  </h3>
                  <p className="text-xs text-slate-500">
                    Configure dates, start/end times, application deadline, and role requirements.
                  </p>
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">Mission Title *</label>
                  <input
                    type="text"
                    required
                    value={missionForm.title}
                    onChange={(e) => setMissionForm({ ...missionForm, title: e.target.value })}
                    className="w-full px-3 py-2 text-sm rounded-lg border border-slate-300 focus:outline-none focus:border-[#0F9D8A]"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">Primary Cause *</label>
                  <input
                    type="text"
                    required
                    value={missionForm.cause}
                    onChange={(e) => setMissionForm({ ...missionForm, cause: e.target.value })}
                    className="w-full px-3 py-2 text-sm rounded-lg border border-slate-300 focus:outline-none focus:border-[#0F9D8A]"
                  />
                </div>
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Mission Description</label>
                <textarea
                  rows={2}
                  value={missionForm.description || ''}
                  onChange={(e) => setMissionForm({ ...missionForm, description: e.target.value })}
                  className="w-full px-3 py-2 text-sm rounded-lg border border-slate-300 focus:outline-none focus:border-[#0F9D8A]"
                />
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-4 gap-3">
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">Mission Date *</label>
                  <input
                    type="date"
                    required
                    value={missionForm.date}
                    onChange={(e) => setMissionForm({ ...missionForm, date: e.target.value })}
                    className="w-full px-3 py-2 text-sm rounded-lg border border-slate-300 focus:outline-none focus:border-[#0F9D8A]"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">Start Time</label>
                  <input
                    type="time"
                    value={missionForm.start_time || '09:00'}
                    onChange={(e) => setMissionForm({ ...missionForm, start_time: e.target.value })}
                    className="w-full px-3 py-2 text-sm rounded-lg border border-slate-300 focus:outline-none focus:border-[#0F9D8A]"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">End Time</label>
                  <input
                    type="time"
                    value={missionForm.end_time || '13:00'}
                    onChange={(e) => setMissionForm({ ...missionForm, end_time: e.target.value })}
                    className="w-full px-3 py-2 text-sm rounded-lg border border-slate-300 focus:outline-none focus:border-[#0F9D8A]"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">Application Deadline</label>
                  <input
                    type="date"
                    value={missionForm.application_deadline || ''}
                    onChange={(e) => setMissionForm({ ...missionForm, application_deadline: e.target.value })}
                    className="w-full px-3 py-2 text-sm rounded-lg border border-slate-300 focus:outline-none focus:border-[#0F9D8A]"
                  />
                </div>
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Time Slot Label *</label>
                <input
                  type="text"
                  required
                  value={missionForm.time_slot}
                  onChange={(e) => setMissionForm({ ...missionForm, time_slot: e.target.value })}
                  className="w-full px-3 py-2 text-sm rounded-lg border border-slate-300 focus:outline-none focus:border-[#0F9D8A]"
                />
              </div>

              {/* Location Fields */}
              <div className="grid grid-cols-1 sm:grid-cols-4 gap-3 bg-slate-50 p-4 rounded-xl border border-slate-200">
                <div>
                  <label className="block text-[11px] font-semibold text-slate-600 mb-1">City</label>
                  <input
                    type="text"
                    value={missionForm.city}
                    onChange={(e) => setMissionForm({ ...missionForm, city: e.target.value })}
                    className="w-full px-3 py-1.5 text-xs rounded-lg border border-slate-300"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-semibold text-slate-600 mb-1">Neighbourhood Area</label>
                  <input
                    type="text"
                    value={missionForm.neighbourhood_name}
                    onChange={(e) => setMissionForm({ ...missionForm, neighbourhood_name: e.target.value })}
                    className="w-full px-3 py-1.5 text-xs rounded-lg border border-slate-300"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-semibold text-slate-600 mb-1">Latitude</label>
                  <input
                    type="number"
                    step="0.0001"
                    value={missionForm.location_lat}
                    onChange={(e) => setMissionForm({ ...missionForm, location_lat: parseFloat(e.target.value) || 0 })}
                    className="w-full px-3 py-1.5 text-xs rounded-lg border border-slate-300"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-semibold text-slate-600 mb-1">Longitude</label>
                  <input
                    type="number"
                    step="0.0001"
                    value={missionForm.location_lng}
                    onChange={(e) => setMissionForm({ ...missionForm, location_lng: parseFloat(e.target.value) || 0 })}
                    className="w-full px-3 py-1.5 text-xs rounded-lg border border-slate-300"
                  />
                </div>
              </div>

              {/* Roles Editor */}
              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <label className="text-xs font-bold text-slate-700 uppercase tracking-wider">Mission Roles</label>
                  <button
                    type="button"
                    onClick={() => {
                      setMissionForm({
                        ...missionForm,
                        roles: [
                          ...missionForm.roles,
                          {
                            role_name: 'Volunteer Assistant',
                            required_skills: ['Teamwork'],
                            qualifications: '',
                            responsibilities: '',
                            people_needed: 4,
                            beginner_friendly: true,
                          },
                        ],
                      });
                    }}
                    className="text-xs text-[#0F9D8A] font-bold flex items-center gap-1 hover:underline"
                  >
                    <Plus className="w-3.5 h-3.5" /> Add Another Role
                  </button>
                </div>

                <div className="space-y-3">
                  {missionForm.roles.map((r, rIdx) => (
                    <div key={rIdx} className="p-4 bg-slate-50 rounded-xl border border-slate-200 space-y-3">
                      <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                        <div className="sm:col-span-2">
                          <label className="block text-[11px] font-semibold text-slate-600 mb-1">Role Title</label>
                          <input
                            type="text"
                            required
                            value={r.role_name}
                            onChange={(e) => {
                              const updated = [...missionForm.roles];
                              updated[rIdx].role_name = e.target.value;
                              setMissionForm({ ...missionForm, roles: updated });
                            }}
                            className="w-full px-3 py-1.5 text-xs rounded-lg border border-slate-300"
                          />
                        </div>
                        <div>
                          <label className="block text-[11px] font-semibold text-slate-600 mb-1">People Needed</label>
                          <input
                            type="number"
                            min="1"
                            value={r.people_needed}
                            onChange={(e) => {
                              const updated = [...missionForm.roles];
                              updated[rIdx].people_needed = parseInt(e.target.value) || 1;
                              setMissionForm({ ...missionForm, roles: updated });
                            }}
                            className="w-full px-3 py-1.5 text-xs rounded-lg border border-slate-300"
                          />
                        </div>
                      </div>

                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                        <div>
                          <label className="block text-[11px] font-semibold text-slate-600 mb-1">
                            Required Skills (Comma-separated)
                          </label>
                          <input
                            type="text"
                            value={r.required_skills?.join(', ') || ''}
                            onChange={(e) => {
                              const updated = [...missionForm.roles];
                              updated[rIdx].required_skills = e.target.value
                                .split(',')
                                .map((s) => s.trim())
                                .filter(Boolean);
                              setMissionForm({ ...missionForm, roles: updated });
                            }}
                            className="w-full px-3 py-1.5 text-xs rounded-lg border border-slate-300"
                          />
                        </div>
                        <div>
                          <label className="block text-[11px] font-semibold text-slate-600 mb-1">
                            Qualifications (Optional)
                          </label>
                          <input
                            type="text"
                            value={r.qualifications || ''}
                            onChange={(e) => {
                              const updated = [...missionForm.roles];
                              updated[rIdx].qualifications = e.target.value;
                              setMissionForm({ ...missionForm, roles: updated });
                            }}
                            placeholder="e.g. Valid Driver License"
                            className="w-full px-3 py-1.5 text-xs rounded-lg border border-slate-300"
                          />
                        </div>
                      </div>

                      <div>
                        <label className="block text-[11px] font-semibold text-slate-600 mb-1">
                          Tasks &amp; Responsibilities
                        </label>
                        <input
                          type="text"
                          value={r.responsibilities || ''}
                          onChange={(e) => {
                            const updated = [...missionForm.roles];
                            updated[rIdx].responsibilities = e.target.value;
                            setMissionForm({ ...missionForm, roles: updated });
                          }}
                          placeholder="Describe key responsibilities..."
                          className="w-full px-3 py-1.5 text-xs rounded-lg border border-slate-300"
                        />
                      </div>

                      <div className="flex items-center justify-between pt-1">
                        <label className="flex items-center gap-2 cursor-pointer">
                          <input
                            type="checkbox"
                            checked={r.beginner_friendly}
                            onChange={(e) => {
                              const updated = [...missionForm.roles];
                              updated[rIdx].beginner_friendly = e.target.checked;
                              setMissionForm({ ...missionForm, roles: updated });
                            }}
                            className="w-4 h-4 rounded text-[#0F9D8A]"
                          />
                          <span className="text-xs font-bold text-slate-700">Beginner Friendly</span>
                        </label>

                        {missionForm.roles.length > 1 && (
                          <button
                            type="button"
                            onClick={() => {
                              const updated = missionForm.roles.filter((_, i) => i !== rIdx);
                              setMissionForm({ ...missionForm, roles: updated });
                            }}
                            className="text-xs text-red-600 hover:text-red-800 font-semibold flex items-center gap-1"
                          >
                            <Trash2 className="w-3.5 h-3.5" /> Remove
                          </button>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              </div>

              {/* AI Review Confirmation */}
              {missionForm.ai_generated && !editingMissionId && (
                <label className="flex items-start gap-2.5 p-3.5 rounded-xl bg-amber-50 border border-amber-200 text-xs text-amber-900 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={aiReviewConfirmed}
                    onChange={(e) => setAiReviewConfirmed(e.target.checked)}
                    className="mt-0.5 w-4 h-4 rounded text-[#0F9D8A]"
                  />
                  <span>
                    <strong>Organisation Review Required:</strong> I have reviewed and verified the AI-generated mission date, time, location, and role requirements before publishing.
                  </span>
                </label>
              )}

              {editingMissionId && (
                <label className="flex items-start gap-2.5 p-3.5 rounded-xl bg-slate-50 border border-slate-200 text-xs text-slate-700 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={confirmReconfirmation}
                    onChange={(e) => setConfirmReconfirmation(e.target.checked)}
                    className="mt-0.5 w-4 h-4 rounded text-[#0F9D8A]"
                  />
                  <span>
                    Confirm volunteer reconfirmation if schedule or location changes affect already-selected volunteers.
                  </span>
                </label>
              )}

              <div className="flex flex-wrap justify-end gap-3 pt-3 border-t border-slate-100">
                <button
                  type="button"
                  onClick={() => {
                    setMissionForm(null);
                    setEditingMissionId(null);
                  }}
                  className="px-4 py-2 rounded-xl text-slate-600 hover:bg-slate-100 font-semibold text-xs"
                >
                  Cancel
                </button>
                {!editingMissionId && (
                  <button
                    type="button"
                    disabled={savingMission}
                    onClick={() => handleSaveMission('draft')}
                    className="px-4 py-2.5 rounded-xl border border-slate-300 bg-white hover:bg-slate-50 text-[#0F2744] font-bold text-xs flex items-center gap-2"
                  >
                    <Save className="w-4 h-4" /> Save as Draft
                  </button>
                )}
                <button
                  type="button"
                  disabled={savingMission || (!editingMissionId && !isVerified)}
                  title={!editingMissionId && !isVerified ? 'Verify NGO before publishing' : ''}
                  onClick={() => handleSaveMission('recruiting')}
                  className="px-6 py-2.5 rounded-xl bg-[#0F2744] hover:bg-[#0A1B30] text-white font-bold text-sm shadow-md flex items-center gap-2 transition-all disabled:opacity-50"
                >
                  <Send className="w-4 h-4 text-[#0F9D8A]" />
                  {savingMission ? 'Saving...' : editingMissionId ? 'Save Changes' : 'Publish Mission'}
                </button>
              </div>
            </div>
          )}
        </div>
      )}

      {/* TAB 3: SMART TEAM COMPOSER */}
      {activeTab === 'team_composer' && (
        <TeamComposerTab
          missions={missions}
          selectedMissionId={selectedMissionId}
          onSelectMission={(id) => setSelectedMissionId(id)}
        />
      )}

      {/* TAB 4: TRAINING & READINESS */}
      {activeTab === 'training' && (
        <TrainingManagerTab
          missions={missions}
          selectedMissionId={selectedMissionId}
          onSelectMission={(id) => setSelectedMissionId(id)}
        />
      )}

      {/* TAB 5: BACKUP & MISSION DAY */}
      {activeTab === 'mission_day' && (
        <MissionDayTab
          missions={missions}
          selectedMissionId={selectedMissionId}
          onSelectMission={(id) => setSelectedMissionId(id)}
          onMissionUpdated={loadMissions}
        />
      )}

      {/* TAB 6: EVALUATIONS & FEEDBACK */}
      {activeTab === 'feedback' && (
        <OrganisationFeedbackImpactTab mode="feedback" />
      )}

      {/* TAB 7: IMPACT & REPORTS */}
      {activeTab === 'impact' && (
        <OrganisationFeedbackImpactTab mode="impact" />
      )}

      {/* TAB 6: ORGANISATION VERIFICATION */}
      {activeTab === 'verification' && (
        <OrganisationVerificationTab
          onStatusChange={(newStatus) => {
            setVerificationStatus(newStatus);
            refreshUser();
          }}
        />
      )}

      {/* Reschedule Modal */}
      {rescheduleModal && (
        <div className="fixed inset-0 z-50 bg-slate-900/50 backdrop-blur-xs flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl border border-slate-200 max-w-md w-full p-6 shadow-2xl space-y-4">
            <h3 className="text-lg font-extrabold text-[#0F2744]">Reschedule: {rescheduleModal.title}</h3>
            <form onSubmit={handleRescheduleSubmit} className="space-y-3 text-xs">
              <div>
                <label className="block font-bold text-slate-700 mb-1">New Date *</label>
                <input
                  type="date"
                  required
                  value={rescheduleForm.date}
                  onChange={(e) => setRescheduleForm({ ...rescheduleForm, date: e.target.value })}
                  className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-bold text-slate-700 mb-1">Start Time</label>
                  <input
                    type="time"
                    value={rescheduleForm.start_time}
                    onChange={(e) => setRescheduleForm({ ...rescheduleForm, start_time: e.target.value })}
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label className="block font-bold text-slate-700 mb-1">End Time</label>
                  <input
                    type="time"
                    value={rescheduleForm.end_time}
                    onChange={(e) => setRescheduleForm({ ...rescheduleForm, end_time: e.target.value })}
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                  />
                </div>
              </div>
              <div>
                <label className="block font-bold text-slate-700 mb-1">Time Slot Label *</label>
                <input
                  type="text"
                  required
                  value={rescheduleForm.time_slot}
                  onChange={(e) => setRescheduleForm({ ...rescheduleForm, time_slot: e.target.value })}
                  className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                />
              </div>
              <label className="flex items-start gap-2 pt-1 cursor-pointer">
                <input
                  type="checkbox"
                  checked={rescheduleForm.confirm_volunteer_reconfirmation}
                  onChange={(e) =>
                    setRescheduleForm({ ...rescheduleForm, confirm_volunteer_reconfirmation: e.target.checked })
                  }
                  className="mt-0.5"
                />
                <span className="text-slate-600">
                  Confirm volunteer reconfirmation if volunteers are already selected.
                </span>
              </label>
              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setRescheduleModal(null)}
                  className="px-4 py-2 rounded-xl border border-slate-200 font-bold text-slate-600"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="px-4 py-2 rounded-xl bg-[#0F9D8A] text-white font-bold"
                >
                  Save Schedule
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
