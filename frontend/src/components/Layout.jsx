import React, { useEffect, useRef, useState } from 'react';
import { NavLink, useLocation } from 'react-router-dom';
import {
  Activity,
  BarChart3,
  Bell,
  Bot,
  ChevronLeft,
  ChevronRight,
  Cpu,
  LayoutDashboard,
  LogOut,
  Menu,
  MessageSquare,
  Moon,
  Server,
  Settings,
  Sun,
  Terminal,
  User,
  Volume2,
  Wifi,
  WifiOff,
  X,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useRobot } from '../context/RobotContext';
import { useTheme } from '../context/ThemeContext';

const NAV_ITEMS = [
  { label: 'Dashboard', to: '/', icon: LayoutDashboard },
  { label: 'Devices', to: '/devices', icon: Cpu },
  { label: 'Live Console', to: '/console', icon: Terminal },
  { label: 'Conversations', to: '/conversations', icon: MessageSquare },
  { label: 'Audio Logs', to: '/audio', icon: Volume2 },
  { label: 'Analytics', to: '/analytics', icon: BarChart3 },
  { label: 'Settings', to: '/settings', icon: Settings },
];

const ROUTE_TITLES = {
  '/': 'Dashboard Overview',
  '/devices': 'Device Fleet & Hardware',
  '/console': 'Live Conversation Console',
  '/conversations': 'Conversation History',
  '/audio': 'Audio Monitor & Logs',
  '/analytics': 'System Analytics',
  '/settings': 'Robot & Server Settings',
};

export default function Layout({ children }) {
  const { user, logout } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const { overview, devices, notifications, clearNotifications, wsConnected } = useRobot();
  const location = useLocation();

  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);
  const menuContainerRef = useRef(null);

  useEffect(() => {
    const onDocClick = (e) => {
      if (menuContainerRef.current && !menuContainerRef.current.contains(e.target)) {
        setNotifOpen(false);
        setProfileOpen(false);
      }
    };
    const onKeyDown = (e) => {
      if (e.key === 'Escape') {
        setNotifOpen(false);
        setProfileOpen(false);
        setMobileOpen(false);
      }
    };
    document.addEventListener('mousedown', onDocClick);
    document.addEventListener('keydown', onKeyDown);
    return () => {
      document.removeEventListener('mousedown', onDocClick);
      document.removeEventListener('keydown', onKeyDown);
    };
  }, []);

  const onlineDevices = devices.filter((d) => d.connection_status === 'ONLINE');
  const onlineSimulators = onlineDevices.filter((d) => d.device_type === 'simulator').length;
  const onlineHardware = onlineDevices.length - onlineSimulators;

  const pageTitle =
    ROUTE_TITLES[location.pathname] ||
    (location.pathname.startsWith('/devices/') ? 'Device Telemetry Details' : 'AI Robot Control');

  return (
    <div className="min-h-screen flex bg-[#F8FAFC] dark:bg-[#090D16] text-[#0F172A] dark:text-[#F8FAFC] transition-colors">
      {/* Mobile backdrop */}
      {mobileOpen && (
        <div
          className="fixed inset-0 z-30 bg-black/50 lg:hidden"
          onClick={() => setMobileOpen(false)}
        />
      )}

      {/* Fixed collapsible left sidebar */}
      <aside
        className={`fixed inset-y-0 left-0 z-40 flex flex-col bg-[#FFFFFF] dark:bg-[#0F1624] border-r border-[#E2E8F0] dark:border-[#1E293B] transition-all duration-200 ${
          collapsed ? 'w-[76px]' : 'w-[240px]'
        } ${mobileOpen ? 'translate-x-0' : '-translate-x-full lg:translate-x-0'}`}
      >
        {/* Brand */}
        <div className="h-16 px-4 flex items-center justify-between border-b border-[#E2E8F0] dark:border-[#1E293B]">
          <div className="flex items-center gap-2.5 overflow-hidden">
            <div className="w-9 h-9 rounded-xl bg-emerald-500/15 text-[#059669] dark:text-[#10B981] flex items-center justify-center shrink-0">
              <Bot className="w-5 h-5" />
            </div>
            {!collapsed && (
              <span className="font-bold text-sm tracking-wide truncate">AI ROBOT CONTROL</span>
            )}
          </div>
          <button
            onClick={() => setCollapsed((c) => !c)}
            className="hidden lg:flex p-1.5 rounded-lg text-[#64748B] dark:text-[#94A3B8] hover:bg-slate-100 dark:hover:bg-slate-800"
            title={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          >
            {collapsed ? <ChevronRight className="w-4 h-4" /> : <ChevronLeft className="w-4 h-4" />}
          </button>
          <button
            onClick={() => setMobileOpen(false)}
            className="lg:hidden p-1.5 rounded-lg text-[#64748B] dark:text-[#94A3B8]"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Navigation links */}
        <nav className="flex-1 px-3 py-4 space-y-1 overflow-y-auto">
          {NAV_ITEMS.map(({ label, to, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              end={to === '/'}
              onClick={() => setMobileOpen(false)}
              className={({ isActive }) =>
                `flex items-center gap-3 px-3 py-2.5 rounded-xl text-sm font-medium transition-colors ${
                  isActive
                    ? 'bg-emerald-500/15 text-[#059669] dark:text-[#10B981]'
                    : 'text-[#64748B] dark:text-[#94A3B8] hover:bg-slate-100 dark:hover:bg-slate-800/60 hover:text-[#0F172A] dark:hover:text-[#F8FAFC]'
                }`
              }
            >
              <Icon className="w-5 h-5 shrink-0" />
              {!collapsed && <span className="truncate">{label}</span>}
            </NavLink>
          ))}
        </nav>

        {/* Logout item */}
        <div className="p-3 border-t border-[#E2E8F0] dark:border-[#1E293B]">
          <button
            onClick={logout}
            className="w-full flex items-center gap-3 px-3 py-2.5 rounded-xl text-sm font-medium text-rose-600 dark:text-rose-400 hover:bg-rose-500/10 transition-colors"
          >
            <LogOut className="w-5 h-5 shrink-0" />
            {!collapsed && <span>Logout</span>}
          </button>
        </div>
      </aside>

      {/* Main Content Area */}
      <div
        className={`flex-1 flex flex-col min-w-0 transition-all duration-200 ${
          collapsed ? 'lg:pl-[76px]' : 'lg:pl-[240px]'
        }`}
      >
        {/* Top Navbar */}
        <header className="sticky top-0 z-20 h-16 px-4 sm:px-6 bg-[#FFFFFF]/90 dark:bg-[#0F1624]/90 backdrop-blur border-b border-[#E2E8F0] dark:border-[#1E293B] flex items-center justify-between gap-4">
          <div className="flex items-center gap-3 min-w-0">
            <button
              onClick={() => setMobileOpen(true)}
              className="lg:hidden p-2 rounded-lg border border-[#E2E8F0] dark:border-[#1E293B]"
            >
              <Menu className="w-5 h-5" />
            </button>
            <h1 className="text-base sm:text-lg font-semibold truncate">{pageTitle}</h1>
          </div>

          <div ref={menuContainerRef} className="flex items-center gap-2 sm:gap-3">
            {/* Device Connection Indicator */}
            <div
              className={`hidden sm:flex items-center gap-2 px-3 py-1.5 rounded-full text-xs font-medium border ${
                onlineDevices.length > 0
                  ? 'bg-emerald-500/10 border-emerald-500/30 text-[#059669] dark:text-[#10B981]'
                  : 'bg-slate-500/10 border-[#E2E8F0] dark:border-[#1E293B] text-[#64748B] dark:text-[#94A3B8]'
              }`}
              title="Active device connections"
            >
              {onlineDevices.length > 0 ? (
                <Wifi className="w-3.5 h-3.5" />
              ) : (
                <WifiOff className="w-3.5 h-3.5" />
              )}
              <span>
                {onlineHardware > 0
                  ? `${onlineHardware} ESP32 Online`
                  : onlineSimulators > 0
                  ? `${onlineSimulators} Simulator Online`
                  : 'No Device Online'}
              </span>
            </div>

            {/* Server & Live WS Indicator */}
            <div
              className="hidden md:flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-medium border border-[#E2E8F0] dark:border-[#1E293B] bg-[#F8FAFC] dark:bg-[#090D16]"
              title={`Backend: ${overview?.server_status || 'ONLINE'} | Dashboard WS: ${wsConnected ? 'Live' : 'Reconnecting'}`}
            >
              <Server className="w-3.5 h-3.5 text-[#14B8A6]" />
              <span>{overview?.server_status === 'ONLINE' ? 'Server Online' : 'Connecting'}</span>
              <span
                className={`w-2 h-2 rounded-full ${
                  wsConnected ? 'bg-[#10B981] animate-pulse' : 'bg-[#F59E0B]'
                }`}
              />
            </div>

            {/* Notifications */}
            <div className="relative">
              <button
                onClick={() => {
                  setNotifOpen((o) => !o);
                  setProfileOpen(false);
                }}
                className="relative p-2 rounded-xl border border-[#E2E8F0] dark:border-[#1E293B] hover:bg-slate-100 dark:hover:bg-slate-800"
                title="Notifications"
              >
                <Bell className="w-4 h-4" />
                {notifications.length > 0 && (
                  <span className="absolute -top-1 -right-1 w-4 h-4 rounded-full bg-[#10B981] text-white text-[10px] font-bold flex items-center justify-center">
                    {Math.min(notifications.length, 9)}
                  </span>
                )}
              </button>

              {notifOpen && (
                <div className="absolute right-0 mt-2 w-80 rounded-2xl bg-[#FFFFFF] dark:bg-[#0F1624] border border-[#E2E8F0] dark:border-[#1E293B] shadow-xl p-3 z-50">
                  <div className="flex items-center justify-between pb-2 mb-2 border-b border-[#E2E8F0] dark:border-[#1E293B]">
                    <span className="text-xs font-semibold uppercase tracking-wider text-[#64748B] dark:text-[#94A3B8]">
                      Real-Time Alerts
                    </span>
                    <button
                      onClick={clearNotifications}
                      className="text-xs text-[#059669] dark:text-[#10B981] hover:underline"
                    >
                      Clear
                    </button>
                  </div>
                  <div className="max-h-64 overflow-y-auto space-y-2">
                    {notifications.length === 0 ? (
                      <p className="text-xs text-[#64748B] dark:text-[#94A3B8] py-4 text-center">
                        No recent events yet.
                      </p>
                    ) : (
                      notifications.map((n) => (
                        <div
                          key={n.id}
                          className="p-2 rounded-lg bg-[#F8FAFC] dark:bg-[#090D16] text-xs border border-[#E2E8F0] dark:border-[#1E293B]"
                        >
                          <div className="flex items-center justify-between font-medium">
                            <span className="text-[#10B981]">{n.event}</span>
                            <span className="text-[10px] text-[#64748B] dark:text-[#94A3B8]">
                              {new Date(n.timestamp).toLocaleTimeString()}
                            </span>
                          </div>
                          <p className="mt-0.5 text-[#0F172A] dark:text-[#F8FAFC] line-clamp-2">
                            {n.message}
                          </p>
                        </div>
                      ))
                    )}
                  </div>
                </div>
              )}
            </div>

            {/* Theme toggle */}
            <button
              onClick={toggleTheme}
              className="p-2 rounded-xl border border-[#E2E8F0] dark:border-[#1E293B] hover:bg-slate-100 dark:hover:bg-slate-800"
              title={`Switch to ${theme === 'dark' ? 'light' : 'dark'} mode`}
            >
              {theme === 'dark' ? <Sun className="w-4 h-4 text-[#F59E0B]" /> : <Moon className="w-4 h-4" />}
            </button>

            {/* User profile menu */}
            <div className="relative">
              <button
                onClick={() => {
                  setProfileOpen((o) => !o);
                  setNotifOpen(false);
                }}
                className="flex items-center gap-2 pl-2 pr-3 py-1.5 rounded-xl border border-[#E2E8F0] dark:border-[#1E293B] hover:bg-slate-100 dark:hover:bg-slate-800 text-xs font-medium"
              >
                <div className="w-6 h-6 rounded-lg bg-emerald-500/20 text-[#059669] dark:text-[#10B981] flex items-center justify-center">
                  <User className="w-3.5 h-3.5" />
                </div>
                <span className="hidden sm:inline">{user || 'Operator'}</span>
              </button>

              {profileOpen && (
                <div className="absolute right-0 mt-2 w-48 rounded-xl bg-[#FFFFFF] dark:bg-[#0F1624] border border-[#E2E8F0] dark:border-[#1E293B] shadow-xl p-2 z-50">
                  <div className="px-2.5 py-2 border-b border-[#E2E8F0] dark:border-[#1E293B] mb-1">
                    <p className="text-xs font-semibold">{user}</p>
                    <p className="text-[11px] text-[#64748B] dark:text-[#94A3B8]">
                      Env: {overview?.environment || 'production'}
                    </p>
                  </div>
                  <button
                    onClick={logout}
                    className="w-full flex items-center gap-2 px-2.5 py-1.5 rounded-lg text-xs text-rose-500 hover:bg-rose-500/10"
                  >
                    <LogOut className="w-3.5 h-3.5" />
                    Sign out
                  </button>
                </div>
              )}
            </div>
          </div>
        </header>

        {/* Page Body */}
        <main className="flex-1 p-4 sm:p-6 max-w-[1600px] w-full mx-auto">{children}</main>
      </div>
    </div>
  );
}
