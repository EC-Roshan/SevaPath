import React, { useState, useEffect } from 'react';
import { api } from '../api';
import {
  ShieldCheck,
  CheckCircle2,
  Clock,
  XCircle,
  Upload,
  FileText,
  Trash2,
  AlertCircle,
  Send,
} from 'lucide-react';

const ORG_TYPES = ['Trust', 'Society', 'Section 8 Company', 'Community Group', 'Other'];

export default function OrganisationVerificationTab({ onStatusChange }) {
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState('');
  const [successMsg, setSuccessMsg] = useState('');

  const [status, setStatus] = useState('not_submitted');
  const [rejectionReason, setRejectionReason] = useState('');
  const [documents, setDocuments] = useState([]);

  const [form, setForm] = useState({
    org_name: '',
    registration_number: '',
    darpan_id: '',
    org_type: 'Trust',
    official_email: '',
    contact: '',
    registered_address: '',
    description: '',
  });

  const loadVerification = async () => {
    try {
      setLoading(true);
      const data = await api.getOrgVerification();
      setStatus(data.verification_status || 'not_submitted');
      setRejectionReason(data.rejection_reason || '');
      setDocuments(data.documents || []);
      setForm({
        org_name: data.org_name || '',
        registration_number: data.registration_number || '',
        darpan_id: data.darpan_id || '',
        org_type: data.org_type || 'Trust',
        official_email: data.official_email || '',
        contact: data.contact || '',
        registered_address: data.registered_address || '',
        description: data.description || '',
      });
      if (onStatusChange) {
        onStatusChange(data.verification_status);
      }
    } catch (err) {
      setError(err.message || 'Failed to load verification details.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadVerification();
  }, []);

  const handleFileUpload = async (docType, file) => {
    if (!file) return;
    try {
      setUploading(true);
      setError('');
      await api.uploadVerificationDocument(docType, file);
      setSuccessMsg(`Uploaded ${file.name} successfully.`);
      await loadVerification();
    } catch (err) {
      setError(err.message || 'Failed to upload document.');
    } finally {
      setUploading(false);
    }
  };

  const handleDeleteDoc = async (docId) => {
    try {
      setError('');
      await api.deleteVerificationDocument(docId);
      await loadVerification();
    } catch (err) {
      setError(err.message || 'Failed to delete document.');
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setSuccessMsg('');
    try {
      setSubmitting(true);
      const res = await api.submitOrgVerification(form);
      setSuccessMsg(res.message);
      await loadVerification();
    } catch (err) {
      setError(err.message || 'Failed to submit verification request.');
    } finally {
      setSubmitting(false);
    }
  };

  const isLocked = status === 'verified';

  if (loading) {
    return (
      <div className="bg-white rounded-2xl border border-slate-200 p-10 text-center text-sm text-slate-500">
        Loading verification status...
      </div>
    );
  }

  return (
    <div className="space-y-6 max-w-4xl">
      {/* Status Banner */}
      <div
        className={`rounded-2xl border p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4 ${
          status === 'verified'
            ? 'bg-emerald-50 border-emerald-200'
            : status === 'pending'
            ? 'bg-orange-50 border-orange-200'
            : status === 'rejected'
            ? 'bg-red-50 border-red-200'
            : 'bg-slate-50 border-slate-200'
        }`}
      >
        <div className="space-y-1">
          <div className="flex items-center gap-2">
            {status === 'verified' && <CheckCircle2 className="w-5 h-5 text-emerald-600" />}
            {status === 'pending' && <Clock className="w-5 h-5 text-[#F28C28]" />}
            {status === 'rejected' && <XCircle className="w-5 h-5 text-red-600" />}
            {status === 'not_submitted' && <ShieldCheck className="w-5 h-5 text-slate-600" />}
            <h2 className="text-base font-extrabold text-[#0F2744]">
              Verification Status:{' '}
              <span className="capitalize">{status.replace('_', ' ')}</span>
            </h2>
          </div>
          <p className="text-xs text-slate-600">
            {status === 'verified'
              ? 'Your organisation is verified! You have a Verified NGO badge and can publish missions.'
              : status === 'pending'
              ? 'Your documents are under manual review by a SevaPath Administrator. You can still prepare mission drafts while waiting.'
              : status === 'rejected'
              ? 'Your verification request was rejected. Please review the reason below, update your details/documents, and resubmit.'
              : 'Submit your organisation registration details and certificate for admin verification. Verified organisations can publish missions.'}
          </p>
          {status === 'rejected' && rejectionReason && (
            <div className="mt-2 p-3 rounded-xl bg-white border border-red-200 text-xs text-red-700 font-medium">
              <span className="font-bold">Admin Rejection Reason:</span> {rejectionReason}
            </div>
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

      {/* Document Upload Section */}
      <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-2xs space-y-4">
        <div>
          <h3 className="text-base font-extrabold text-[#0F2744]">1. Verification Documents</h3>
          <p className="text-xs text-slate-500 mt-0.5">
            Upload your Registration Certificate (required) and any optional supporting documents (PDF, PNG, JPG, TXT, DOCX up to 5 MB).
          </p>
        </div>

        {!isLocked && (
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <label className="border-2 border-dashed border-slate-200 hover:border-[#0F9D8A] rounded-xl p-4 cursor-pointer transition-colors block bg-slate-50/50">
              <div className="flex items-center gap-3">
                <div className="w-9 h-9 rounded-lg bg-teal-50 text-[#0F9D8A] flex items-center justify-center">
                  <Upload className="w-4 h-4" />
                </div>
                <div>
                  <div className="text-xs font-bold text-[#0F2744]">Registration Certificate *</div>
                  <div className="text-[11px] text-slate-500">Click to upload certificate</div>
                </div>
              </div>
              <input
                type="file"
                className="hidden"
                disabled={uploading}
                onChange={(e) => handleFileUpload('registration_certificate', e.target.files?.[0])}
              />
            </label>

            <label className="border-2 border-dashed border-slate-200 hover:border-[#0F9D8A] rounded-xl p-4 cursor-pointer transition-colors block bg-slate-50/50">
              <div className="flex items-center gap-3">
                <div className="w-9 h-9 rounded-lg bg-slate-100 text-slate-600 flex items-center justify-center">
                  <Upload className="w-4 h-4" />
                </div>
                <div>
                  <div className="text-xs font-bold text-[#0F2744]">Supporting Document (Optional)</div>
                  <div className="text-[11px] text-slate-500">Trust deed, 80G, or DARPAN slip</div>
                </div>
              </div>
              <input
                type="file"
                className="hidden"
                disabled={uploading}
                onChange={(e) => handleFileUpload('supporting_document', e.target.files?.[0])}
              />
            </label>
          </div>
        )}

        {documents.length > 0 ? (
          <div className="space-y-2 pt-2">
            {documents.map((doc) => (
              <div
                key={doc.id}
                className="flex items-center justify-between p-3 rounded-xl bg-slate-50 border border-slate-200 text-xs"
              >
                <div className="flex items-center gap-2">
                  <FileText className="w-4 h-4 text-[#0F9D8A]" />
                  <span className="font-bold text-slate-800">{doc.file_name}</span>
                  <span className="px-2 py-0.5 rounded-full bg-white border border-slate-200 text-[10px] font-semibold text-slate-500 capitalize">
                    {doc.doc_type.replace('_', ' ')}
                  </span>
                </div>
                {!isLocked && (
                  <button
                    type="button"
                    onClick={() => handleDeleteDoc(doc.id)}
                    className="text-red-600 hover:text-red-700 p-1"
                    title="Remove document"
                  >
                    <Trash2 className="w-4 h-4" />
                  </button>
                )}
              </div>
            ))}
          </div>
        ) : (
          <div className="text-xs text-slate-400 italic">No verification documents uploaded yet.</div>
        )}
      </div>

      {/* Verification Form */}
      <form onSubmit={handleSubmit} className="bg-white rounded-2xl border border-slate-200 p-6 shadow-2xs space-y-4">
        <div>
          <h3 className="text-base font-extrabold text-[#0F2744]">2. Organisation Registration Details</h3>
          <p className="text-xs text-slate-500 mt-0.5">
            Note: Providing an NGO DARPAN ID helps admin review, but does not automatically verify your organisation.
          </p>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-xs">
          <div>
            <label className="block font-bold text-slate-700 mb-1">Organisation Name *</label>
            <input
              type="text"
              required
              disabled={isLocked}
              value={form.org_name}
              onChange={(e) => setForm({ ...form, org_name: e.target.value })}
              className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-[#0F9D8A] disabled:bg-slate-50"
            />
          </div>

          <div>
            <label className="block font-bold text-slate-700 mb-1">Organisation Type *</label>
            <select
              required
              disabled={isLocked}
              value={form.org_type}
              onChange={(e) => setForm({ ...form, org_type: e.target.value })}
              className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-[#0F9D8A] disabled:bg-slate-50"
            >
              {ORG_TYPES.map((t) => (
                <option key={t} value={t}>{t}</option>
              ))}
            </select>
          </div>

          <div>
            <label className="block font-bold text-slate-700 mb-1">Registration Number *</label>
            <input
              type="text"
              required
              disabled={isLocked}
              placeholder="e.g. UP/LKO/2024/001234"
              value={form.registration_number}
              onChange={(e) => setForm({ ...form, registration_number: e.target.value })}
              className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-[#0F9D8A] disabled:bg-slate-50"
            />
          </div>

          <div>
            <label className="block font-bold text-slate-700 mb-1">NGO DARPAN ID (Optional)</label>
            <input
              type="text"
              disabled={isLocked}
              placeholder="e.g. UP/2024/0123456"
              value={form.darpan_id}
              onChange={(e) => setForm({ ...form, darpan_id: e.target.value })}
              className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-[#0F9D8A] disabled:bg-slate-50"
            />
          </div>

          <div>
            <label className="block font-bold text-slate-700 mb-1">Official Email *</label>
            <input
              type="email"
              required
              disabled={isLocked}
              value={form.official_email}
              onChange={(e) => setForm({ ...form, official_email: e.target.value })}
              className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-[#0F9D8A] disabled:bg-slate-50"
            />
          </div>

          <div>
            <label className="block font-bold text-slate-700 mb-1">Contact Number *</label>
            <input
              type="text"
              required
              disabled={isLocked}
              placeholder="+91-9876543210"
              value={form.contact}
              onChange={(e) => setForm({ ...form, contact: e.target.value })}
              className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-[#0F9D8A] disabled:bg-slate-50"
            />
          </div>

          <div className="sm:col-span-2">
            <label className="block font-bold text-slate-700 mb-1">Registered Address *</label>
            <input
              type="text"
              required
              disabled={isLocked}
              value={form.registered_address}
              onChange={(e) => setForm({ ...form, registered_address: e.target.value })}
              className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-[#0F9D8A] disabled:bg-slate-50"
            />
          </div>

          <div className="sm:col-span-2">
            <label className="block font-bold text-slate-700 mb-1">Organisation Description *</label>
            <textarea
              rows={3}
              required
              disabled={isLocked}
              value={form.description}
              onChange={(e) => setForm({ ...form, description: e.target.value })}
              className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-[#0F9D8A] disabled:bg-slate-50"
            />
          </div>
        </div>

        {!isLocked && (
          <div className="pt-2 flex justify-end">
            <button
              type="submit"
              disabled={submitting}
              className="px-5 py-2.5 rounded-xl bg-[#0F9D8A] hover:bg-[#0C8575] disabled:opacity-50 text-white text-xs font-bold flex items-center gap-2 shadow-sm transition-colors"
            >
              <Send className="w-3.5 h-3.5" />
              {submitting
                ? 'Submitting...'
                : status === 'rejected'
                ? 'Resubmit for Verification'
                : 'Submit Verification Request'}
            </button>
          </div>
        )}
      </form>
    </div>
  );
}
