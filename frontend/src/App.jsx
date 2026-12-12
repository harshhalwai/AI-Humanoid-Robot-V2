import React from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import Layout from './components/Layout';
import { AuthProvider, useAuth } from './context/AuthContext';
import { RobotProvider } from './context/RobotContext';
import { ThemeProvider } from './context/ThemeContext';
import AnalyticsPage from './pages/AnalyticsPage';
import AudioLogsPage from './pages/AudioLogsPage';
import ConversationsPage from './pages/ConversationsPage';
import DashboardPage from './pages/DashboardPage';
import DeviceDetailPage from './pages/DeviceDetailPage';
import DevicesPage from './pages/DevicesPage';
import LiveConsolePage from './pages/LiveConsolePage';
import LoginPage from './pages/LoginPage';
import SettingsPage from './pages/SettingsPage';

function AppRoutes() {
  const { isAuthenticated, loading } = useAuth();

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-[#F8FAFC] dark:bg-[#090D16] text-sm text-[#64748B]">
        Initializing AI Robot Control Center...
      </div>
    );
  }

  if (!isAuthenticated) {
    return <LoginPage />;
  }

  return (
    <RobotProvider>
      <Layout>
        <Routes>
          <Route path="/" element={<DashboardPage />} />
          <Route path="/devices" element={<DevicesPage />} />
          <Route path="/devices/:deviceId" element={<DeviceDetailPage />} />
          <Route path="/console" element={<LiveConsolePage />} />
          <Route path="/conversations" element={<ConversationsPage />} />
          <Route path="/audio" element={<AudioLogsPage />} />
          <Route path="/analytics" element={<AnalyticsPage />} />
          <Route path="/settings" element={<SettingsPage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </Layout>
    </RobotProvider>
  );
}

export default function App() {
  return (
    <ThemeProvider>
      <AuthProvider>
        <BrowserRouter>
          <AppRoutes />
        </BrowserRouter>
      </AuthProvider>
    </ThemeProvider>
  );
}
