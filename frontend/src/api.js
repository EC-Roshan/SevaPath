// API helper client for SevaPath

const API_BASE = '/api';

export function getAuthToken() {
  return localStorage.getItem('sevapath_token');
}

export function setAuthToken(token) {
  if (token) {
    localStorage.setItem('sevapath_token', token);
  } else {
    localStorage.removeItem('sevapath_token');
  }
}

export async function request(endpoint, options = {}) {
  const token = getAuthToken();
  const headers = {
    'Content-Type': 'application/json',
    ...(options.headers || {}),
  };

  if (token) {
    headers['Authorization'] = `Bearer ${token}`;
  }

  const response = await fetch(`${API_BASE}${endpoint}`, {
    ...options,
    headers,
  });

  const data = await response.json().catch(() => ({}));

  if (!response.ok) {
    const errorMsg = data.detail || data.message || 'Request failed';
    throw new Error(errorMsg);
  }

  return data;
}

export const api = {
  // Auth
  login: (email, password) => request('/auth/login', {
    method: 'POST',
    body: JSON.stringify({ email, password })
  }),
  signup: (payload) => request('/auth/signup', {
    method: 'POST',
    body: JSON.stringify(payload)
  }),
  getMe: () => request('/auth/me'),

  // Volunteer Profile
  getVolunteerProfile: () => request('/volunteer/profile'),
  updateVolunteerProfile: (profile) => request('/volunteer/profile', {
    method: 'PUT',
    body: JSON.stringify(profile)
  }),

  // Organisation Profile
  getOrgProfile: () => request('/organisation/profile'),
  updateOrgProfile: (profile) => request('/organisation/profile', {
    method: 'PUT',
    body: JSON.stringify(profile)
  }),

  // AI Mission Builder
  aiParseMission: (prompt) => request('/missions/ai-parse', {
    method: 'POST',
    body: JSON.stringify({ prompt })
  }),

  // Missions & Lifecycle
  createMission: (missionData) => request('/missions', {
    method: 'POST',
    body: JSON.stringify(missionData)
  }),
  updateMission: (missionId, missionData) => request(`/missions/${missionId}`, {
    method: 'PUT',
    body: JSON.stringify(missionData)
  }),
  publishMission: (missionId) => request(`/missions/${missionId}/publish`, {
    method: 'POST'
  }),
  transitionMissionStatus: (missionId, status, reason = null) => request(`/missions/${missionId}/status`, {
    method: 'PATCH',
    body: JSON.stringify({ status, reason })
  }),
  rescheduleMission: (missionId, payload) => request(`/missions/${missionId}/reschedule`, {
    method: 'PATCH',
    body: JSON.stringify(payload)
  }),
  cancelMission: (missionId, reason = null) => request(`/missions/${missionId}/cancel`, {
    method: 'POST',
    body: JSON.stringify({ status: 'cancelled', reason })
  }),
  listMissions: (orgOnly = false) => request(`/missions?org_only=${orgOnly}`),
  getMissionDetail: (missionId) => request(`/missions/${missionId}`),
  getMissionApplicants: (missionId) => request(`/missions/${missionId}/applicants`),

  // Smart Team Composer
  suggestMissionTeam: (missionId) => request(`/missions/${missionId}/team/suggest`, {
    method: 'POST'
  }),
  getSavedMissionTeam: (missionId) => request(`/missions/${missionId}/team`),
  saveMissionTeam: (missionId, payload) => request(`/missions/${missionId}/team`, {
    method: 'PUT',
    body: JSON.stringify(payload)
  }),

  // Organisation Verification
  getOrgVerification: () => request('/organisation/verification'),
  submitOrgVerification: (payload) => request('/organisation/verification', {
    method: 'POST',
    body: JSON.stringify(payload)
  }),
  uploadVerificationDocument: async (docType, file) => {
    const token = getAuthToken();
    const formData = new FormData();
    formData.append('doc_type', docType);
    formData.append('file', file);
    const response = await fetch(`${API_BASE}/organisation/verification/documents`, {
      method: 'POST',
      headers: token ? { Authorization: `Bearer ${token}` } : {},
      body: formData,
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw new Error(data.detail || data.message || 'Document upload failed');
    }
    return data;
  },
  deleteVerificationDocument: (docId) => request(`/organisation/verification/documents/${docId}`, {
    method: 'DELETE'
  }),

  // Admin Portal
  getAdminOverview: () => request('/admin/overview'),
  getAdminVolunteers: () => request('/admin/volunteers'),
  getAdminOrganisations: () => request('/admin/organisations'),
  getAdminMissions: () => request('/admin/missions'),
  updateUserAccountStatus: (userId, isActive) => request(`/admin/users/${userId}/status`, {
    method: 'PATCH',
    body: JSON.stringify({ is_active: isActive })
  }),
  reviewOrgVerification: (orgId, decision, rejectionReason = null) => request(`/admin/verifications/${orgId}/decision`, {
    method: 'PATCH',
    body: JSON.stringify({ decision, rejection_reason: rejectionReason })
  }),
  downloadAdminVerificationDoc: async (docId, fileName) => {
    const token = getAuthToken();
    const response = await fetch(`${API_BASE}/admin/verification-documents/${docId}`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!response.ok) {
      throw new Error('Failed to download document');
    }
    const blob = await response.blob();
    const url = window.URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = fileName || 'document';
    document.body.appendChild(a);
    a.click();
    a.remove();
    window.URL.revokeObjectURL(url);
  },

  // Batch 2: Team Finalization & Assignments (Task 7 & 8)
  finalizeTeamAssignments: (missionId) => request(`/missions/${missionId}/team/finalize`, {
    method: 'POST'
  }),
  getMyMissions: () => request('/volunteer/my-missions'),
  acceptAssignment: (applicationId) => request(`/volunteer/assignments/${applicationId}/accept`, {
    method: 'POST'
  }),
  declineAssignment: (applicationId, reason = null) => request(`/volunteer/assignments/${applicationId}/decline`, {
    method: 'POST',
    body: JSON.stringify({ reason })
  }),
  cancelAssignment: (applicationId, reason = null) => request(`/volunteer/assignments/${applicationId}/cancel`, {
    method: 'POST',
    body: JSON.stringify({ reason })
  }),
  completeChecklist: (applicationId) => request(`/volunteer/assignments/${applicationId}/checklist`, {
    method: 'POST'
  }),
  getMissionBackups: (missionId) => request(`/missions/${missionId}/backups`),
  manualBackupOffer: (missionId, vacatedApplicationId, replacementVolunteerId) => request(`/missions/${missionId}/backups/manual-offer`, {
    method: 'POST',
    body: JSON.stringify({ vacated_application_id: vacatedApplicationId, replacement_volunteer_id: replacementVolunteerId })
  }),

  // Batch 2: Training & Mentoring (Task 6)
  listOrgTrainingModules: (missionId = null) => request(missionId ? `/organisation/training-modules?mission_id=${missionId}` : '/organisation/training-modules'),
  createTrainingModule: (payload) => request('/organisation/training-modules', {
    method: 'POST',
    body: JSON.stringify(payload)
  }),
  updateTrainingModule: (moduleId, payload) => request(`/organisation/training-modules/${moduleId}`, {
    method: 'PUT',
    body: JSON.stringify(payload)
  }),
  assignTrainingToVolunteers: (moduleId, payload) => request(`/organisation/training-modules/${moduleId}/assign`, {
    method: 'POST',
    body: JSON.stringify(payload)
  }),
  verifyTrainingReadiness: (assignmentId) => request(`/organisation/training-progress/${assignmentId}/verify`, {
    method: 'PATCH'
  }),
  getMyTrainingCentre: () => request('/volunteer/training'),
  updateMyTrainingProgress: (assignmentId, payload) => request(`/volunteer/training/${assignmentId}/progress`, {
    method: 'PATCH',
    body: JSON.stringify(payload)
  }),
  getMissionMentoring: (missionId) => request(`/missions/${missionId}/mentoring`),
  assignOrReplaceMentor: (payload) => request('/organisation/mentoring', {
    method: 'POST',
    body: JSON.stringify(payload)
  }),
  getMyMentoring: () => request('/volunteer/mentoring'),
  updateMentoringSession: (sessionId, payload) => request(`/volunteer/mentoring/${sessionId}`, {
    method: 'PATCH',
    body: JSON.stringify(payload)
  }),
  getMissionReadiness: (missionId) => request(`/organisation/missions/${missionId}/readiness`),

  // Batch 2: Notifications, SMS & Reminders (Task 9)
  getNotifications: () => request('/notifications'),
  getUnreadNotificationCount: () => request('/notifications/unread-count'),
  markNotificationRead: (id) => request(`/notifications/${id}/read`, { method: 'PATCH' }),
  markAllNotificationsRead: () => request('/notifications/mark-all-read', { method: 'POST' }),
  getAdminNotificationsSms: () => request('/admin/notifications-sms'),
  processAdminReminders: (hoursAhead = 24) => request(`/admin/reminders/process?hours_ahead=${hoursAhead}`, { method: 'POST' }),

  // Batch 2: Mission Day, Attendance & Tasks (Task 10)
  toggleDemoAttendanceOverride: (missionId, enabled) => request(`/missions/${missionId}/demo-attendance-override?enabled=${enabled}`, {
    method: 'PATCH'
  }),
  getMissionDayDashboard: (missionId) => request(`/missions/${missionId}/mission-day`),
  checkInAssignment: (applicationId) => request(`/volunteer/assignments/${applicationId}/check-in`, { method: 'POST' }),
  checkOutAssignment: (applicationId) => request(`/volunteer/assignments/${applicationId}/check-out`, { method: 'POST' }),
  verifyOrCorrectAttendance: (attendanceId, payload) => request(`/organisation/attendance/${attendanceId}`, {
    method: 'PATCH',
    body: JSON.stringify(payload)
  }),
  markVolunteerAbsent: (applicationId, remarks = null) => request(`/organisation/assignments/${applicationId}/mark-absent`, {
    method: 'POST',
    body: JSON.stringify({ remarks })
  }),
  createMissionTask: (missionId, payload) => request(`/missions/${missionId}/tasks`, {
    method: 'POST',
    body: JSON.stringify(payload)
  }),
  reassignMissionTask: (taskId, volunteerIds) => request(`/organisation/tasks/${taskId}/reassign`, {
    method: 'PATCH',
    body: JSON.stringify({ volunteer_ids: volunteerIds })
  }),
  resolveMissionTask: (taskId, status, resolutionNote = null) => request(`/organisation/tasks/${taskId}/resolve`, {
    method: 'PATCH',
    body: JSON.stringify({ status, resolution_note: resolutionNote })
  }),
  getVolunteerActiveMissions: () => request('/volunteer/active-mission'),
  updateVolunteerTask: (taskAssignmentId, payload) => request(`/volunteer/task-assignments/${taskAssignmentId}`, {
    method: 'PATCH',
    body: JSON.stringify(payload)
  }),
  completeMission: (missionId, completionNotes = null) => request(`/missions/${missionId}/complete`, {
    method: 'POST',
    body: JSON.stringify({ completion_notes: completionNotes })
  }),

  // Batch 3: Two-Way Feedback (Task 11)
  submitVolunteerFeedback: (missionId, payload) => request(`/volunteer/missions/${missionId}/feedback`, {
    method: 'POST',
    body: JSON.stringify(payload)
  }),
  getVolunteerFeedback: () => request('/volunteer/feedback'),
  submitOrgFeedback: (missionId, payload) => request(`/organisation/missions/${missionId}/feedback`, {
    method: 'POST',
    body: JSON.stringify(payload)
  }),
  getOrgFeedback: () => request('/organisation/feedback'),

  // Batch 3: Verified Experience & Growth (Task 12)
  getVolunteerGrowth: () => request('/volunteer/growth'),
  getVolunteerContributionSummary: () => request('/volunteer/contribution-summary'),
  verifyVolunteerSkill: (payload) => request('/organisation/skills/verify', {
    method: 'POST',
    body: JSON.stringify(payload)
  }),

  // Batch 3: Community Impact (Task 14)
  createImpactReport: (missionId, payload) => request(`/organisation/missions/${missionId}/impact-report`, {
    method: 'POST',
    body: JSON.stringify(payload)
  }),
  updateImpactReport: (missionId, payload) => request(`/organisation/missions/${missionId}/impact-report`, {
    method: 'PUT',
    body: JSON.stringify(payload)
  }),
  getVolunteerImpact: () => request('/volunteer/impact'),
  getOrgImpact: (startDate = '', endDate = '') => {
    const params = new URLSearchParams();
    if (startDate) params.set('start_date', startDate);
    if (endDate) params.set('end_date', endDate);
    const qs = params.toString();
    return request(qs ? `/organisation/impact?${qs}` : '/organisation/impact');
  },
  getAdminImpact: () => request('/admin/impact'),

  // Recommendations & Matching
  getRecommendations: () => request('/volunteer/recommendations'),

  // Applications
  applyToRole: (missionRoleId) => request('/applications/apply', {
    method: 'POST',
    body: JSON.stringify({ mission_role_id: missionRoleId })
  }),
  inviteVolunteer: (volunteerId, missionRoleId) => request(`/applications/invite?volunteer_id=${volunteerId}&mission_role_id=${missionRoleId}`, {
    method: 'POST'
  }),
  updateApplicationStatus: (applicationId, status) => request(`/applications/${applicationId}/status`, {
    method: 'PATCH',
    body: JSON.stringify({ status })
  }),
  getMyApplications: () => request('/volunteer/applications'),
};

