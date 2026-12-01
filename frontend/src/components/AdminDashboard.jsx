import React, { useState, useEffect } from 'react';
import { api } from '../api';
import {
  ShieldCheck,
  Users,
  Building2,
  ClipboardList,
  CheckCircle2,
  XCircle,
  Clock,
  AlertCircle,
  RefreshCw,
  FileText,
  Download,
  UserCheck,
  UserX,
  Search,
  Bell,
  MessageSquare,
  BarChart3,
} from 'lucide-react';

export default function AdminDashboard() {
  const [activeTab, setActiveTab] = useState('overview'); // overview | organisations | volunteers | missions | sms_logs | impact
  const [overview, setOverview] = useState(null);
  const [volunteers, setVolunteers] = useState([]);
  const [organisations, setOrganisations] = useState([]);
  const [missions, setMissions] = useState([]);
  const [smsDashboard, setSmsDashboard] = useState(null);
  const [platformImpact, setPlatformImpact] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [successMsg, setSuccessMsg] = useState('');

  // Rejection modal state
  const [rejectOrg, setRejectOrg] = useState(null);
  const [rejectionReason, setRejectionReason] = useState('');
  const [processingId, setProcessingId] = useState(null);
  const [orgFilter, setOrgFilter] = useState('all'); // all | pending | verified | rejected | not_submitted
  const [searchQuery, setSearchQuery] = useState('');

  const loadAll = async () => {
    try {
      setLoading(true);
      setError('');
      const [ov, vols, orgs, miss, smsData, impData] = await Promise.all([
        api.getAdminOverview(),
        api.getAdminVolunteers(),
        api.getAdminOrganisations(),
        api.getAdminMissions(),
        api.getAdminNotificationsSms(),
        api.getAdminImpact(),
      ]);
      setOverview(ov);
      setVolunteers(vols);
      setOrganisations(orgs);
      setMissions(miss);
      setSmsDashboard(smsData);
      setPlatformImpact(impData);
    } catch (err) {
      setError(err.message || 'Failed to load admin dashboard data.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAll();
  }, []);

  const handleToggleUserStatus = async (userId, currentActive, label) => {
    try {
      setProcessingId(`user-${userId}`);
      setError('');
      const res = await api.updateUserAccountStatus(userId, !currentActive);
      setSuccessMsg(res.message || `Updated account status for ${label}.`);
      await loadAll();
    } catch (err) {
      setError(err.message || 'Failed to update account status.');
    } finally {
      setProcessingId(null);
    }
  };

  const handleApproveOrg = async (org) => {
    try {
      setProcessingId(`org-${org.id}`);
      setError('');
      const res = await api.reviewOrgVerification(org.id, 'verified');
      setSuccessMsg(res.message);
      await loadAll();
    } catch (err) {
      setError(err.message || 'Failed to approve organisation.');
    } finally {
      setProcessingId(null);
    }
  };

  const handleRejectSubmit = async (e) => {
    e.preventDefault();
    if (!rejectOrg) return;
    if (!rejectionReason.trim()) {
      setError('Please enter a rejection reason.');
      return;
    }
    try {
      setProcessingId(`org-${rejectOrg.id}`);
      setError('');
      const res = await api.reviewOrgVerification(rejectOrg.id, 'rejected', rejectionReason.trim());
      setSuccessMsg(res.message);
      setRejectOrg(null);
      setRejectionReason('');
      await loadAll();
    } catch (err) {
      setError(err.message || 'Failed to reject organisation.');
    } finally {
      setProcessingId(null);
    }
  };

  const getVerificationBadge = (status) => {
    switch (status) {
      case 'verified':
        return (
          <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-bold bg-emerald-100 text-emerald-800 border border-emerald-200">
            <CheckCircle2 className="w-3.5 h-3.5" /> Verified
          </span>
        );
      case 'pending':
        return (
          <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-bold bg-orange-100 text-[#F28C28] border border-orange-200">
            <Clock className="w-3.5 h-3.5" /> Pending Review
          </span>
        );
      case 'rejected':
        return (
          <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-bold bg-red-100 text-red-700 border border-red-200">
            <XCircle className="w-3.5 h-3.5" /> Rejected
          </span>
        );
      default:
        return (
          <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-semibold bg-slate-100 text-slate-600 border border-slate-200">
            Not Submitted
          </span>
        );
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
      <span className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-bold border capitalize ${cls}`}>
        {(status || 'published').replace('_', ' ')}
      </span>
    );
  };

  const filteredOrgs = organisations.filter((o) => {
    if (orgFilter !== 'all' && o.verification_status !== orgFilter) return false;
    if (searchQuery.trim()) {
      const q = searchQuery.toLowerCase();
      return (
        o.org_name.toLowerCase().includes(q) ||
        o.email.toLowerCase().includes(q) ||
        (o.darpan_id || '').toLowerCase().includes(q)
      );
    }
    return true;
  });

  const filteredVolunteers = volunteers.filter((v) => {
    if (!searchQuery.trim()) return true;
    const q = searchQuery.toLowerCase();
    return (
      v.name.toLowerCase().includes(q) ||
      v.email.toLowerCase().includes(q) ||
      (v.neighbourhood_name || '').toLowerCase().includes(q)
    );
  });

  const filteredMissions = missions.filter((m) => {
    if (!searchQuery.trim()) return true;
    const q = searchQuery.toLowerCase();
    return (
      m.title.toLowerCase().includes(q) ||
      m.org_name.toLowerCase().includes(q) ||
      m.cause.toLowerCase().includes(q)
    );
  });

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
      {/* Header Banner */}
      <div className="bg-[#0F2744] rounded-2xl p-6 sm:p-8 text-white mb-6 shadow-sm">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div>
            <div className="flex items-center gap-2 mb-1">
              <span className="px-2.5 py-0.5 rounded-full bg-orange-500/20 text-[#F28C28] border border-orange-400/30 text-xs font-bold flex items-center gap-1">
                <ShieldCheck className="w-3.5 h-3.5" /> Admin Governance Portal
              </span>
            </div>
            <h1 className="text-2xl sm:text-3xl font-extrabold tracking-tight">
              SevaPath Operations & Verification
            </h1>
            <p className="text-slate-300 text-sm mt-1">
              Review NGO verification requests, manage volunteer and organisation accounts, and monitor community missions.
            </p>
          </div>

          <button
            onClick={loadAll}
            disabled={loading}
            className="self-start md:self-auto px-4 py-2 rounded-xl bg-white/10 hover:bg-white/20 text-white text-xs font-semibold flex items-center gap-1.5 border border-white/20 transition-colors"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} /> Refresh Data
          </button>
        </div>
      </div>

      {/* Alerts */}
      {error && (
        <div className="mb-5 p-4 rounded-xl bg-red-50 border border-red-200 text-red-700 text-sm flex items-center justify-between">
          <span className="flex items-center gap-2">
            <AlertCircle className="w-4 h-4 shrink-0" /> {error}
          </span>
          <button onClick={() => setError('')} className="font-bold text-xs">Dismiss</button>
        </div>
      )}
      {successMsg && (
        <div className="mb-5 p-4 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-800 text-sm flex items-center justify-between">
          <span className="flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 shrink-0" /> {successMsg}
          </span>
          <button onClick={() => setSuccessMsg('')} className="font-bold text-xs">Dismiss</button>
        </div>
      )}

      {/* Navigation Tabs */}
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-200 mb-6 pb-1">
        <div className="flex gap-2 overflow-x-auto">
          {[
            { id: 'overview', label: 'Overview', icon: ShieldCheck },
            {
              id: 'organisations',
              label: `Organisations & Verifications${overview?.pending_verifications ? ` (${overview.pending_verifications} pending)` : ''}`,
              icon: Building2,
            },
            { id: 'volunteers', label: `Volunteers (${volunteers.length})`, icon: Users },
            { id: 'missions', label: `Missions (${missions.length})`, icon: ClipboardList },
            { id: 'sms_logs', label: 'Notifications & SMS Logs', icon: MessageSquare },
            { id: 'impact', label: 'Platform Impact', icon: BarChart3 },
          ].map((tab) => {
            const Icon = tab.icon;
            const active = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                onClick={() => setActiveTab(tab.id)}
                className={`px-4 py-2.5 text-xs sm:text-sm font-bold flex items-center gap-2 border-b-2 transition-colors whitespace-nowrap ${
                  active
                    ? 'border-[#0F9D8A] text-[#0F2744]'
                    : 'border-transparent text-slate-500 hover:text-[#0F2744]'
                }`}
              >
                <Icon className={`w-4 h-4 ${active ? 'text-[#0F9D8A]' : ''}`} />
                {tab.label}
              </button>
            );
          })}
        </div>

        {activeTab !== 'overview' && (
          <div className="relative w-full sm:w-64 mb-2 sm:mb-0">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
            <input
              type="text"
              placeholder="Search records..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="w-full pl-9 pr-3 py-1.5 text-xs rounded-xl border border-slate-200 bg-white focus:outline-none focus:ring-2 focus:ring-[#0F9D8A]"
            />
          </div>
        )}
      </div>

      {loading && !overview ? (
        <div className="bg-white rounded-2xl border border-slate-200 p-12 text-center text-slate-500 text-sm">
          Loading platform governance data...
        </div>
      ) : (
        <>
          {/* OVERVIEW TAB */}
          {activeTab === 'overview' && overview && (
            <div className="space-y-6">
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
                <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-2xs">
                  <div className="text-xs font-bold text-slate-500 uppercase">Total Volunteers</div>
                  <div className="text-3xl font-black text-[#0F2744] mt-2">{overview.total_volunteers}</div>
                  <div className="text-xs text-[#0F9D8A] font-semibold mt-1">Registered community members</div>
                </div>

                <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-2xs">
                  <div className="text-xs font-bold text-slate-500 uppercase">Total Organisations</div>
                  <div className="text-3xl font-black text-[#0F2744] mt-2">{overview.total_organisations}</div>
                  <div className="text-xs text-slate-500 mt-1">
                    <span className="font-bold text-emerald-700">{overview.verified_organisations}</span> verified
                  </div>
                </div>

                <div className="bg-white p-5 rounded-2xl border border-orange-200 bg-orange-50/40 shadow-2xs">
                  <div className="text-xs font-bold text-[#F28C28] uppercase">Pending NGO Verifications</div>
                  <div className="text-3xl font-black text-[#0F2744] mt-2">{overview.pending_verifications}</div>
                  <button
                    onClick={() => {
                      setOrgFilter('pending');
                      setActiveTab('organisations');
                    }}
                    className="text-xs font-bold text-[#F28C28] hover:underline mt-1"
                  >
                    Review queue →
                  </button>
                </div>

                <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-2xs">
                  <div className="text-xs font-bold text-slate-500 uppercase">Verified Organisations</div>
                  <div className="text-3xl font-black text-emerald-700 mt-2">{overview.verified_organisations}</div>
                  <div className="text-xs text-slate-500 mt-1">Authorized to publish missions</div>
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
                <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-2xs">
                  <div className="text-xs font-bold text-slate-500 uppercase">Total Missions</div>
                  <div className="text-3xl font-black text-[#0F2744] mt-2">{overview.total_missions}</div>
                  <div className="text-xs text-slate-500 mt-1">Across all lifecycle stages</div>
                </div>
                <div className="bg-white p-5 rounded-2xl border border-teal-200 bg-teal-50/30 shadow-2xs">
                  <div className="text-xs font-bold text-[#0F9D8A] uppercase">Active Missions</div>
                  <div className="text-3xl font-black text-[#0F2744] mt-2">{overview.active_missions}</div>
                  <div className="text-xs text-slate-600 mt-1">Published, recruiting, preparing, or in progress</div>
                </div>
                <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-2xs">
                  <div className="text-xs font-bold text-slate-500 uppercase">Completed Missions</div>
                  <div className="text-3xl font-black text-[#0F2744] mt-2">{overview.completed_missions}</div>
                  <div className="text-xs text-slate-500 mt-1">Finished community initiatives</div>
                </div>
              </div>
            </div>
          )}

          {/* ORGANISATIONS & VERIFICATIONS TAB */}
          {activeTab === 'organisations' && (
            <div className="space-y-4">
              <div className="flex flex-wrap gap-2">
                {[
                  { id: 'all', label: 'All' },
                  { id: 'pending', label: 'Pending Review' },
                  { id: 'verified', label: 'Verified' },
                  { id: 'rejected', label: 'Rejected' },
                  { id: 'not_submitted', label: 'Not Submitted' },
                ].map((f) => (
                  <button
                    key={f.id}
                    onClick={() => setOrgFilter(f.id)}
                    className={`px-3 py-1.5 rounded-xl text-xs font-bold border transition-colors ${
                      orgFilter === f.id
                        ? 'bg-[#0F2744] text-white border-[#0F2744]'
                        : 'bg-white text-slate-600 border-slate-200 hover:bg-slate-50'
                    }`}
                  >
                    {f.label}
                  </button>
                ))}
              </div>

              {filteredOrgs.length === 0 ? (
                <div className="bg-white rounded-2xl border border-slate-200 p-10 text-center text-slate-500 text-sm">
                  No organisations match the selected filter.
                </div>
              ) : (
                <div className="space-y-4">
                  {filteredOrgs.map((org) => (
                    <div
                      key={org.id}
                      className="bg-white rounded-2xl border border-slate-200 p-5 sm:p-6 shadow-2xs space-y-4"
                    >
                      <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-4">
                        <div className="space-y-1">
                          <div className="flex flex-wrap items-center gap-2">
                            <h3 className="text-lg font-extrabold text-[#0F2744]">{org.org_name}</h3>
                            {getVerificationBadge(org.verification_status)}
                            <span
                              className={`px-2 py-0.5 rounded-full text-[11px] font-bold ${
                                org.is_active
                                  ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                                  : 'bg-red-50 text-red-700 border border-red-200'
                              }`}
                            >
                              {org.is_active ? 'Account Active' : 'Suspended'}
                            </span>
                          </div>
                          <p className="text-xs text-slate-500">
                            Account Email: <span className="font-semibold text-slate-700">{org.email}</span> • City: {org.location_city} • Missions: {org.missions_count}
                          </p>
                        </div>

                        <div className="flex flex-wrap items-center gap-2">
                          {org.verification_status !== 'verified' && (
                            <button
                              onClick={() => handleApproveOrg(org)}
                              disabled={processingId === `org-${org.id}` || org.verification_status === 'not_submitted'}
                              title={org.verification_status === 'not_submitted' ? 'Organisation must submit verification first' : ''}
                              className="px-3.5 py-2 rounded-xl bg-[#0F9D8A] hover:bg-[#0C8575] disabled:opacity-40 text-white text-xs font-bold flex items-center gap-1.5 transition-colors"
                            >
                              <CheckCircle2 className="w-3.5 h-3.5" /> Approve NGO
                            </button>
                          )}
                          {org.verification_status === 'pending' && (
                            <button
                              onClick={() => {
                                setRejectOrg(org);
                                setRejectionReason('');
                              }}
                              disabled={processingId === `org-${org.id}`}
                              className="px-3.5 py-2 rounded-xl bg-red-50 hover:bg-red-100 text-red-700 border border-red-200 text-xs font-bold flex items-center gap-1.5 transition-colors"
                            >
                              <XCircle className="w-3.5 h-3.5" /> Reject
                            </button>
                          )}
                          <button
                            onClick={() => handleToggleUserStatus(org.user_id, org.is_active, org.org_name)}
                            disabled={processingId === `user-${org.user_id}`}
                            className={`px-3.5 py-2 rounded-xl text-xs font-bold border flex items-center gap-1.5 transition-colors ${
                              org.is_active
                                ? 'bg-slate-50 hover:bg-red-50 text-slate-700 hover:text-red-700 border-slate-200'
                                : 'bg-emerald-50 hover:bg-emerald-100 text-emerald-700 border-emerald-200'
                            }`}
                          >
                            {org.is_active ? (
                              <>
                                <UserX className="w-3.5 h-3.5" /> Suspend
                              </>
                            ) : (
                              <>
                                <UserCheck className="w-3.5 h-3.5" /> Activate
                              </>
                            )}
                          </button>
                        </div>
                      </div>

                      {/* Verification Details Grid */}
                      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 bg-slate-50 p-4 rounded-xl border border-slate-100 text-xs">
                        <div>
                          <span className="text-slate-400 font-semibold block">Registration No.</span>
                          <span className="font-bold text-slate-800">{org.registration_number || '—'}</span>
                        </div>
                        <div>
                          <span className="text-slate-400 font-semibold block">NGO DARPAN ID</span>
                          <span className="font-bold text-slate-800">{org.darpan_id || '—'}</span>
                        </div>
                        <div>
                          <span className="text-slate-400 font-semibold block">Organisation Type</span>
                          <span className="font-bold text-slate-800">{org.org_type || '—'}</span>
                        </div>
                        <div>
                          <span className="text-slate-400 font-semibold block">Official Contact</span>
                          <span className="font-bold text-slate-800">{org.official_email || org.email} ({org.contact || '—'})</span>
                        </div>
                        <div className="sm:col-span-2">
                          <span className="text-slate-400 font-semibold block">Registered Address</span>
                          <span className="text-slate-700">{org.registered_address || '—'}</span>
                        </div>
                        <div className="sm:col-span-2">
                          <span className="text-slate-400 font-semibold block">Description</span>
                          <span className="text-slate-700">{org.description || '—'}</span>
                        </div>
                      </div>

                      {org.rejection_reason && (
                        <div className="p-3 rounded-xl bg-red-50 border border-red-200 text-xs text-red-700">
                          <span className="font-bold">Rejection Reason:</span> {org.rejection_reason}
                        </div>
                      )}

                      {/* Uploaded Documents */}
                      {org.documents && org.documents.length > 0 && (
                        <div className="space-y-2">
                          <div className="text-xs font-bold text-slate-600">Submitted Verification Documents</div>
                          <div className="flex flex-wrap gap-2">
                            {org.documents.map((doc) => (
                              <button
                                key={doc.id}
                                onClick={() => api.downloadAdminVerificationDoc(doc.id, doc.file_name)}
                                className="inline-flex items-center gap-2 px-3 py-1.5 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-800 text-xs font-semibold border border-slate-200 transition-colors"
                              >
                                <FileText className="w-3.5 h-3.5 text-[#0F9D8A]" />
                                <span>{doc.file_name}</span>
                                <span className="text-[10px] text-slate-500 uppercase">({doc.doc_type.replace('_', ' ')})</span>
                                <Download className="w-3.5 h-3.5 text-slate-500" />
                              </button>
                            ))}
                          </div>
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          {/* VOLUNTEERS TAB */}
          {activeTab === 'volunteers' && (
            <div className="bg-white rounded-2xl border border-slate-200 overflow-hidden shadow-2xs">
              {filteredVolunteers.length === 0 ? (
                <div className="p-10 text-center text-slate-500 text-sm">No volunteers found.</div>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left border-collapse">
                    <thead>
                      <tr className="bg-slate-50 border-b border-slate-200 text-[11px] font-bold uppercase text-slate-500">
                        <th className="py-3 px-4">Volunteer</th>
                        <th className="py-3 px-4">Experience</th>
                        <th className="py-3 px-4">Neighbourhood</th>
                        <th className="py-3 px-4">Skills</th>
                        <th className="py-3 px-4">Apps</th>
                        <th className="py-3 px-4">Status</th>
                        <th className="py-3 px-4 text-right">Action</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 text-xs">
                      {filteredVolunteers.map((v) => (
                        <tr key={v.id} className="hover:bg-slate-50/70">
                          <td className="py-3 px-4">
                            <div className="font-bold text-[#0F2744]">{v.name}</div>
                            <div className="text-slate-400">{v.email}</div>
                          </td>
                          <td className="py-3 px-4 capitalize font-semibold text-slate-700">{v.experience_level}</td>
                          <td className="py-3 px-4 text-slate-600">{v.neighbourhood_name} ({v.max_distance_km}km)</td>
                          <td className="py-3 px-4">
                            <div className="flex flex-wrap gap-1 max-w-xs">
                              {(v.skills || []).slice(0, 3).map((s) => (
                                <span key={s} className="px-2 py-0.5 rounded-md bg-teal-50 text-[#0F9D8A] font-medium text-[11px]">
                                  {s}
                                </span>
                              ))}
                            </div>
                          </td>
                          <td className="py-3 px-4 font-bold text-slate-700">{v.applications_count}</td>
                          <td className="py-3 px-4">
                            <span
                              className={`px-2 py-0.5 rounded-full text-[11px] font-bold ${
                                v.is_active ? 'bg-emerald-100 text-emerald-800' : 'bg-red-100 text-red-700'
                              }`}
                            >
                              {v.is_active ? 'Active' : 'Suspended'}
                            </span>
                          </td>
                          <td className="py-3 px-4 text-right">
                            <button
                              onClick={() => handleToggleUserStatus(v.user_id, v.is_active, v.name)}
                              disabled={processingId === `user-${v.user_id}`}
                              className={`px-3 py-1.5 rounded-lg font-bold border text-xs transition-colors ${
                                v.is_active
                                  ? 'border-slate-200 text-slate-700 hover:bg-red-50 hover:text-red-700'
                                  : 'border-emerald-200 bg-emerald-50 text-emerald-700 hover:bg-emerald-100'
                              }`}
                            >
                              {v.is_active ? 'Suspend' : 'Activate'}
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          )}

          {/* MISSIONS TAB */}
          {activeTab === 'missions' && (
            <div className="bg-white rounded-2xl border border-slate-200 overflow-hidden shadow-2xs">
              {filteredMissions.length === 0 ? (
                <div className="p-10 text-center text-slate-500 text-sm">No missions found.</div>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left border-collapse">
                    <thead>
                      <tr className="bg-slate-50 border-b border-slate-200 text-[11px] font-bold uppercase text-slate-500">
                        <th className="py-3 px-4">Mission</th>
                        <th className="py-3 px-4">Organisation</th>
                        <th className="py-3 px-4">Schedule</th>
                        <th className="py-3 px-4">Location</th>
                        <th className="py-3 px-4">Roles / Needed</th>
                        <th className="py-3 px-4">Status</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 text-xs">
                      {filteredMissions.map((m) => (
                        <tr key={m.id} className="hover:bg-slate-50/70">
                          <td className="py-3 px-4">
                            <div className="font-bold text-[#0F2744]">{m.title}</div>
                            <div className="text-slate-400">{m.cause}</div>
                          </td>
                          <td className="py-3 px-4">
                            <div className="font-semibold text-slate-800">{m.org_name}</div>
                            <div className="mt-0.5">{getVerificationBadge(m.org_verification_status)}</div>
                          </td>
                          <td className="py-3 px-4 text-slate-700">
                            <div className="font-semibold">{m.date}</div>
                            <div className="text-slate-400">{m.time_slot}</div>
                          </td>
                          <td className="py-3 px-4 text-slate-600">{m.neighbourhood_name}, {m.city}</td>
                          <td className="py-3 px-4 font-semibold text-slate-700">
                            {m.roles_count} roles • {m.total_people_needed} needed
                          </td>
                          <td className="py-3 px-4">{getMissionStatusBadge(m.status)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          )}
        </>
      )}

          {/* NOTIFICATIONS & SMS LOGS TAB (TASK 9.9 & 9.10) */}
          {activeTab === 'sms_logs' && smsDashboard && (
            <div className="space-y-6">
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
                <div className="bg-white p-4 rounded-2xl border border-slate-200">
                  <div className="text-[11px] font-bold text-slate-500 uppercase">SMS Mode</div>
                  <div className="text-xl font-black text-[#0F2744] mt-1 uppercase">{smsDashboard.sms_mode}</div>
                  <div className="text-[11px] text-slate-400">Provider: {smsDashboard.sms_provider}</div>
                </div>
                <div className="bg-white p-4 rounded-2xl border border-slate-200">
                  <div className="text-[11px] font-bold text-slate-500 uppercase">Total Notifications</div>
                  <div className="text-xl font-black text-[#0F2744] mt-1">{smsDashboard.total_notifications}</div>
                </div>
                <div className="bg-white p-4 rounded-2xl border border-teal-200 bg-teal-50/30">
                  <div className="text-[11px] font-bold text-[#0F9D8A] uppercase">Simulated SMS</div>
                  <div className="text-xl font-black text-[#0F2744] mt-1">{smsDashboard.simulated_sms_count}</div>
                </div>
                <div className="bg-white p-4 rounded-2xl border border-emerald-200 bg-emerald-50/30">
                  <div className="text-[11px] font-bold text-emerald-700 uppercase">Provider Accepted</div>
                  <div className="text-xl font-black text-[#0F2744] mt-1">{smsDashboard.provider_accepted_sms_count}</div>
                </div>
                <div className="bg-white p-4 rounded-2xl border border-red-200 bg-red-50/30">
                  <div className="text-[11px] font-bold text-red-700 uppercase">Failed SMS</div>
                  <div className="text-xl font-black text-[#0F2744] mt-1">{smsDashboard.failed_sms_count}</div>
                </div>
              </div>

              <div className="bg-white rounded-2xl border border-slate-200 p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                <div>
                  <h3 className="text-sm font-extrabold text-[#0F2744] flex items-center gap-2">
                    <Bell className="w-4 h-4 text-[#0F9D8A]" /> Mission Reminder Processor (Asia/Kolkata)
                  </h3>
                  <p className="text-xs text-slate-500">
                    Processes due 24h, 2h, and confirmation-deadline reminders without creating duplicates.
                  </p>
                </div>
                <button
                  onClick={async () => {
                    try {
                      setError('');
                      const res = await api.processAdminReminders(24);
                      setSuccessMsg(`Processed due reminders at ${res.processed_at_ist}. Sent: ${res.reminders_sent}.`);
                      await loadAll();
                    } catch (err) {
                      setError(err.message);
                    }
                  }}
                  className="px-4 py-2 rounded-xl bg-[#0F2744] hover:bg-[#0A1B30] text-white text-xs font-bold shrink-0"
                >
                  Process Due Reminders
                </button>
              </div>

              <div className="bg-white rounded-2xl border border-slate-200 overflow-hidden shadow-2xs">
                <div className="px-5 py-3 border-b border-slate-100 font-bold text-sm text-[#0F2744]">
                  Recent SMS Delivery Logs
                </div>
                {smsDashboard.recent_logs.length === 0 ? (
                  <div className="p-8 text-center text-xs text-slate-400">No SMS delivery logs recorded yet.</div>
                ) : (
                  <div className="overflow-x-auto">
                    <table className="w-full text-left border-collapse text-xs">
                      <thead>
                        <tr className="bg-slate-50 border-b border-slate-200 text-[11px] uppercase text-slate-500">
                          <th className="py-2.5 px-4">Event</th>
                          <th className="py-2.5 px-4">Phone (Masked)</th>
                          <th className="py-2.5 px-4">Mode</th>
                          <th className="py-2.5 px-4">Status</th>
                          <th className="py-2.5 px-4">Message</th>
                          <th className="py-2.5 px-4">Notes</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {smsDashboard.recent_logs.map((log) => (
                          <tr key={log.id} className="hover:bg-slate-50/70">
                            <td className="py-2.5 px-4 font-bold text-[#0F2744]">{log.event_type}</td>
                            <td className="py-2.5 px-4 font-mono text-slate-600">{log.masked_phone}</td>
                            <td className="py-2.5 px-4 uppercase font-semibold">{log.delivery_mode}</td>
                            <td className="py-2.5 px-4">
                              <span
                                className={`px-2 py-0.5 rounded-full text-[10px] font-bold uppercase ${
                                  log.delivery_status === 'simulated'
                                    ? 'bg-teal-50 text-[#0F9D8A]'
                                    : log.delivery_status === 'provider_accepted' || log.delivery_status === 'delivered'
                                    ? 'bg-emerald-100 text-emerald-800'
                                    : log.delivery_status === 'failed'
                                    ? 'bg-red-100 text-red-700'
                                    : 'bg-slate-100 text-slate-600'
                                }`}
                              >
                                {log.delivery_status}
                              </span>
                            </td>
                            <td className="py-2.5 px-4 text-slate-600 max-w-xs truncate">{log.message_body}</td>
                            <td className="py-2.5 px-4 text-slate-400 max-w-xs truncate">{log.error_description || log.provider_message_id || '—'}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            </div>
          )}

          {/* PLATFORM IMPACT ANALYTICS TAB (TASK 14.4) */}
          {activeTab === 'impact' && platformImpact && (
            <div className="space-y-6">
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
                <div className="bg-white p-5 rounded-2xl border border-slate-200">
                  <div className="text-xs font-bold text-slate-500 uppercase">Verified Hours</div>
                  <div className="text-3xl font-black text-[#0F9D8A] mt-1">{platformImpact.platform_kpis.verified_participation_hours}</div>
                </div>
                <div className="bg-white p-5 rounded-2xl border border-slate-200">
                  <div className="text-xs font-bold text-slate-500 uppercase">Active Verified Vols</div>
                  <div className="text-3xl font-black text-[#0F2744] mt-1">{platformImpact.platform_kpis.active_verified_volunteers}</div>
                </div>
                <div className="bg-white p-5 rounded-2xl border border-slate-200">
                  <div className="text-xs font-bold text-slate-500 uppercase">Reported Beneficiaries</div>
                  <div className="text-3xl font-black text-[#F28C28] mt-1">{platformImpact.platform_kpis.reported_beneficiary_contacts}</div>
                </div>
                <div className="bg-white p-5 rounded-2xl border border-slate-200">
                  <div className="text-xs font-bold text-slate-500 uppercase">Impact Reports</div>
                  <div className="text-3xl font-black text-[#0F2744] mt-1">{platformImpact.platform_kpis.impact_reports_submitted}</div>
                </div>
              </div>

              <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                {/* Cause Distribution Bar Chart */}
                <div className="bg-white rounded-2xl border border-slate-200 p-5 space-y-3">
                  <h3 className="text-sm font-extrabold text-[#0F2744]">Cause Distribution</h3>
                  {Object.keys(platformImpact.cause_distribution).length === 0 ? (
                    <div className="text-xs text-slate-400 italic">No missions yet.</div>
                  ) : (
                    <div className="space-y-2.5">
                      {Object.entries(platformImpact.cause_distribution).map(([cause, count]) => {
                        const maxC = Math.max(...Object.values(platformImpact.cause_distribution), 1);
                        const pct = Math.round((count / maxC) * 100);
                        return (
                          <div key={cause} className="text-xs">
                            <div className="flex justify-between font-bold text-slate-700 mb-1">
                              <span>{cause}</span>
                              <span>{count} mission(s)</span>
                            </div>
                            <div className="w-full bg-slate-100 h-2 rounded-full overflow-hidden">
                              <div className="h-full bg-[#0F9D8A] rounded-full" style={{ width: `${pct}%` }} />
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  )}
                </div>

                {/* Attendance & Backup Outcomes */}
                <div className="bg-white rounded-2xl border border-slate-200 p-5 space-y-4">
                  <h3 className="text-sm font-extrabold text-[#0F2744]">Attendance &amp; Backup Outcomes</h3>
                  <div className="grid grid-cols-2 gap-3 text-xs">
                    <div className="p-3 rounded-xl bg-emerald-50 border border-emerald-200">
                      <span className="text-emerald-800 font-bold block">Verified Attendances</span>
                      <span className="text-xl font-black text-[#0F2744]">{platformImpact.attendance_trends.verified_attendances}</span>
                    </div>
                    <div className="p-3 rounded-xl bg-red-50 border border-red-200">
                      <span className="text-red-700 font-bold block">Verified Absences</span>
                      <span className="text-xl font-black text-[#0F2744]">{platformImpact.attendance_trends.verified_absences}</span>
                    </div>
                  </div>
                  <div className="grid grid-cols-4 gap-2 text-xs text-center">
                    {Object.entries(platformImpact.backup_outcomes).map(([k, v]) => (
                      <div key={k} className="p-2.5 rounded-xl bg-slate-50 border border-slate-200">
                        <div className="font-black text-base text-[#0F2744]">{v}</div>
                        <div className="text-[10px] uppercase font-bold text-slate-500">{k}</div>
                      </div>
                    ))}
                  </div>
                </div>
              </div>

              {platformImpact.recent_reports?.length > 0 && (
                <div className="bg-white rounded-2xl border border-slate-200 p-5 space-y-3">
                  <h3 className="text-sm font-extrabold text-[#0F2744]">Recent Mission Impact Reports</h3>
                  <div className="space-y-2">
                    {platformImpact.recent_reports.map((rep) => (
                      <div key={rep.id} className="p-3.5 rounded-xl bg-slate-50 border border-slate-200 text-xs">
                        <div className="flex justify-between font-bold text-[#0F2744]">
                          <span>{rep.mission_title} ({rep.org_name})</span>
                          <span className="text-[#0F9D8A]">{rep.beneficiaries_reached} beneficiaries • {rep.service_units_delivered} {rep.unit_type}</span>
                        </div>
                        <p className="text-slate-600 mt-1">{rep.outcome_summary}</p>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}

          {/* Rejection Reason Modal */}
      {rejectOrg && (
        <div className="fixed inset-0 z-50 bg-slate-900/50 backdrop-blur-xs flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl border border-slate-200 max-w-md w-full p-6 shadow-2xl space-y-4">
            <h3 className="text-lg font-extrabold text-[#0F2744]">Reject Verification: {rejectOrg.org_name}</h3>
            <p className="text-xs text-slate-500">
              Provide a clear reason so the organisation can correct their details or documents and resubmit.
            </p>
            <form onSubmit={handleRejectSubmit} className="space-y-4">
              <textarea
                rows={4}
                required
                value={rejectionReason}
                onChange={(e) => setRejectionReason(e.target.value)}
                placeholder="e.g., Registration certificate is illegible or registration number does not match the uploaded document."
                className="w-full rounded-xl border border-slate-200 p-3 text-sm focus:outline-none focus:ring-2 focus:ring-[#0F9D8A]"
              />
              <div className="flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setRejectOrg(null)}
                  className="px-4 py-2 rounded-xl border border-slate-200 text-xs font-bold text-slate-600 hover:bg-slate-50"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={processingId === `org-${rejectOrg.id}`}
                  className="px-4 py-2 rounded-xl bg-red-600 hover:bg-red-700 text-white text-xs font-bold"
                >
                  Confirm Rejection
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
