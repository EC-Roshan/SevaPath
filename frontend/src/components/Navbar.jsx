import React, { useState, useEffect, useCallback } from 'react';
import { useAuth } from '../AuthContext';
import { api } from '../api';
import { HeartHandshake, LogOut, Sparkles, ChevronDown, Bell, CheckCheck } from 'lucide-react';

function formatRelativeTime(isoStr) {
  if (!isoStr) return '';
  const dt = new Date(isoStr.endsWith('Z') ? isoStr : `${isoStr}Z`);
  const diffSec = Math.max(0, Math.floor((Date.now() - dt.getTime()) / 1000));
  if (diffSec < 60) return 'Just now';
  if (diffSec < 3600) return `${Math.floor(diffSec / 60)}m ago`;
  if (diffSec < 86400) return `${Math.floor(diffSec / 3600)}h ago`;
  return `${Math.floor(diffSec / 86400)}d ago`;
}

export default function Navbar({ onOpenAuthModal, onNavigate }) {
  const { user, logout } = useAuth();
  const [userDropdownOpen, setUserDropdownOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [notifications, setNotifications] = useState([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [notifLoading, setNotifLoading] = useState(false);

  const loadUnreadCount = useCallback(async () => {
    if (!user) return;
    try {
      const res = await api.getUnreadNotificationCount();
      setUnreadCount(res.unread_count || 0);
    } catch {
      // ignore transient errors
    }
  }, [user]);

  const loadNotifications = async () => {
    if (!user) return;
    try {
      setNotifLoading(true);
      const list = await api.getNotifications();
      setNotifications(list);
      setUnreadCount(list.filter((n) => !n.is_read).length);
    } catch {
      // ignore
    } finally {
      setNotifLoading(false);
    }
  };

  useEffect(() => {
    if (!user) return;
    loadUnreadCount();
    const timer = setInterval(loadUnreadCount, 30000);
    return () => clearInterval(timer);
  }, [user, loadUnreadCount]);

  const handleToggleNotif = () => {
    const next = !notifOpen;
    setNotifOpen(next);
    setUserDropdownOpen(false);
    if (next) loadNotifications();
  };

  const handleMarkRead = async (id) => {
    try {
      await api.markNotificationRead(id);
      setNotifications((prev) => prev.map((n) => (n.id === id ? { ...n, is_read: true } : n)));
      setUnreadCount((c) => Math.max(0, c - 1));
    } catch {
      // ignore
    }
  };

  const handleMarkAllRead = async () => {
    try {
      await api.markAllNotificationsRead();
      setNotifications((prev) => prev.map((n) => ({ ...n, is_read: true })));
      setUnreadCount(0);
    } catch {
      // ignore
    }
  };

  const displayName = user
    ? user.role === 'admin'
      ? user.profile?.name || 'Platform Admin'
      : user.role === 'volunteer'
      ? user.profile?.name || 'Volunteer'
      : user.profile?.org_name || 'Organisation'
    : '';

  const getInitials = (name) => {
    if (!name) return 'U';
    return name
      .split(' ')
      .map((n) => n[0])
      .slice(0, 2)
      .join('')
      .toUpperCase();
  };

  return (
    <header className="bg-white/95 backdrop-blur-md border-b border-slate-200 sticky top-0 z-40 shadow-xs">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-18 flex items-center justify-between">
        {/* Brand */}
        <div 
          onClick={() => onNavigate && onNavigate('home')} 
          className="flex items-center space-x-3 cursor-pointer group"
        >
          <div className="w-10 h-10 rounded-xl bg-[#0F2744] flex items-center justify-center text-white shadow-sm group-hover:bg-[#0A1B30] transition-colors">
            <HeartHandshake className="w-6 h-6 text-[#0F9D8A]" />
          </div>
          <div>
            <div className="flex items-center space-x-2">
              <span className="text-2xl font-black tracking-tight text-[#0F2744]">SevaPath</span>
              <span className="text-[11px] px-2 py-0.5 rounded-full bg-teal-50 text-[#0F9D8A] font-bold border border-teal-200 flex items-center gap-1">
                <Sparkles className="w-3 h-3" /> AI Matched
              </span>
            </div>
            <p className="text-[11px] text-slate-500 font-medium hidden sm:block">
              Community Volunteer Network
            </p>
          </div>
        </div>

        {/* Right side controls */}
        <div className="flex items-center space-x-3">
          {user && (
            <div className="relative">
              <button
                onClick={handleToggleNotif}
                aria-label="Notifications"
                className="relative p-2.5 rounded-xl hover:bg-slate-50 border border-slate-200 text-[#0F2744] transition-colors"
              >
                <Bell className="w-4 h-4" />
                {unreadCount > 0 && (
                  <span className="absolute -top-1 -right-1 min-w-[18px] h-[18px] px-1 rounded-full bg-[#F28C28] text-white text-[10px] font-black flex items-center justify-center">
                    {unreadCount > 99 ? '99+' : unreadCount}
                  </span>
                )}
              </button>

              {notifOpen && (
                <div className="absolute right-0 mt-2 w-80 sm:w-96 bg-white rounded-2xl shadow-xl border border-slate-200 z-50 overflow-hidden">
                  <div className="px-4 py-3 border-b border-slate-100 flex items-center justify-between bg-slate-50">
                    <span className="text-xs font-extrabold text-[#0F2744]">
                      Notifications ({unreadCount} unread)
                    </span>
                    <button
                      onClick={handleMarkAllRead}
                      className="text-[11px] font-bold text-[#0F9D8A] hover:underline flex items-center gap-1"
                    >
                      <CheckCheck className="w-3.5 h-3.5" /> Mark all read
                    </button>
                  </div>
                  <div className="max-h-80 overflow-y-auto divide-y divide-slate-100">
                    {notifLoading ? (
                      <div className="p-6 text-center text-xs text-slate-400">Loading notifications...</div>
                    ) : notifications.length === 0 ? (
                      <div className="p-6 text-center text-xs text-slate-400">No notifications yet.</div>
                    ) : (
                      notifications.map((n) => (
                        <div
                          key={n.id}
                          onClick={() => !n.is_read && handleMarkRead(n.id)}
                          className={`p-3.5 text-xs cursor-pointer transition-colors ${
                            n.is_read ? 'bg-white hover:bg-slate-50' : 'bg-teal-50/50 hover:bg-teal-50'
                          }`}
                        >
                          <div className="flex items-start justify-between gap-2">
                            <span className="font-bold text-[#0F2744]">{n.title}</span>
                            <span className="text-[10px] text-slate-400 shrink-0">{formatRelativeTime(n.created_at)}</span>
                          </div>
                          <p className="text-slate-600 mt-0.5 leading-relaxed">{n.message}</p>
                        </div>
                      ))
                    )}
                  </div>
                </div>
              )}
            </div>
          )}

          {user ? (
            <div className="relative">
              <button
                onClick={() => setUserDropdownOpen(!userDropdownOpen)}
                className="flex items-center space-x-3 p-1.5 pr-3 rounded-xl hover:bg-slate-50 border border-slate-200 transition-colors"
              >
                <div className="w-8 h-8 rounded-lg bg-[#0F9D8A] text-white flex items-center justify-center font-bold text-xs shadow-xs">
                  {getInitials(displayName)}
                </div>
                <div className="text-left hidden sm:block">
                  <div className="text-xs font-bold text-[#0F2744] leading-tight max-w-[140px] truncate">
                    {displayName}
                  </div>
                  <div className="text-[10px] capitalize text-slate-500 font-semibold flex items-center gap-1">
                    {user.role === 'admin' ? (
                      <span className="text-[#F28C28] font-bold">Platform Admin</span>
                    ) : user.role === 'organisation' ? (
                      <span className="text-[#0F2744] font-bold">Community Organisation</span>
                    ) : (
                      <span className="text-[#0F9D8A] font-bold">Volunteer Member</span>
                    )}
                  </div>
                </div>
                <ChevronDown className="w-4 h-4 text-slate-400" />
              </button>

              {userDropdownOpen && (
                <div className="absolute right-0 mt-2 w-56 bg-white rounded-xl shadow-xl border border-slate-200 py-2 z-50 animate-in fade-in slide-in-from-top-1">
                  <div className="px-4 py-2 border-b border-slate-100">
                    <p className="text-xs font-bold text-[#0F2744] truncate">{displayName}</p>
                    <p className="text-[11px] text-slate-400 truncate">{user.email}</p>
                  </div>

                  <div className="py-1">
                    <button
                      onClick={() => {
                        setUserDropdownOpen(false);
                        logout();
                      }}
                      className="w-full text-left px-4 py-2 text-xs text-red-600 hover:bg-red-50 font-semibold flex items-center gap-2 transition-colors"
                    >
                      <LogOut className="w-3.5 h-3.5" />
                      Sign Out
                    </button>
                  </div>
                </div>
              )}
            </div>
          ) : (
            <div className="flex items-center space-x-3">
              <button
                onClick={() => onOpenAuthModal('login')}
                className="text-xs sm:text-sm font-bold text-[#0F2744] hover:text-[#0F9D8A] px-3 py-2 transition-colors"
              >
                Sign In
              </button>
              <button
                onClick={() => onOpenAuthModal('signup')}
                className="text-xs sm:text-sm font-bold text-white bg-[#0F9D8A] hover:bg-[#0C8575] px-4 py-2 rounded-xl transition-all shadow-xs"
              >
                Join SevaPath
              </button>
            </div>
          )}
        </div>
      </div>
    </header>
  );
}
