import React from 'react';
import { fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it } from 'vitest';
import DeviceCard from '../components/DeviceCard';
import KpiCards from '../components/KpiCards';
import LiveActivityFeed from '../components/LiveActivityFeed';
import { ThemeProvider, useTheme } from '../context/ThemeContext';

function ThemeProbe() {
  const { theme, toggleTheme } = useTheme();
  return (
    <button onClick={toggleTheme} data-testid="theme-probe">
      {theme}
    </button>
  );
}

describe('Frontend Core Components', () => {
  it('persists dark and light mode preference in localStorage', () => {
    localStorage.removeItem('robot_dashboard_theme');
    render(
      <ThemeProvider>
        <ThemeProbe />
      </ThemeProvider>
    );
    const btn = screen.getByTestId('theme-probe');
    expect(btn.textContent).toBe('dark');
    expect(document.documentElement.classList.contains('dark')).toBe(true);

    fireEvent.click(btn);
    expect(btn.textContent).toBe('light');
    expect(document.documentElement.classList.contains('dark')).toBe(false);
    expect(localStorage.getItem('robot_dashboard_theme')).toBe('light');
  });

  it('renders KPI cards from live backend overview metrics', () => {
    render(
      <KpiCards
        overview={{
          connected_devices: 2,
          total_devices: 3,
          simulator_devices_online: 1,
          total_conversations: 14,
          questions_processed: 42,
          avg_processing_duration_sec: 0.72,
          uptime_seconds: 3665,
          gemini_configured: true,
        }}
      />
    );
    expect(screen.getByText('Connected Devices')).toBeInTheDocument();
    expect(screen.getByText('2')).toBeInTheDocument();
    expect(screen.getByText('1 simulator active')).toBeInTheDocument();
    expect(screen.getByText('42')).toBeInTheDocument();
    expect(screen.getByText('1h 1m')).toBeInTheDocument();
  });

  it('distinguishes SIMULATOR vs ESP32 hardware badges clearly on DeviceCard', () => {
    const simDevice = {
      device_id: 'sim-01',
      device_name: 'Simulated Robot',
      device_type: 'simulator',
      firmware_version: 'sim-2.0.0',
      ip_address: '127.0.0.1',
      connection_status: 'ONLINE',
      operating_state: 'LISTENING',
      wifi_signal: -48,
      battery_level: 100,
      connected_at: new Date().toISOString(),
    };
    const hwDevice = {
      ...simDevice,
      device_id: 'esp32-01',
      device_name: 'Physical Head',
      device_type: 'esp32',
    };

    render(
      <MemoryRouter>
        <DeviceCard device={simDevice} />
        <DeviceCard device={hwDevice} />
      </MemoryRouter>
    );

    expect(screen.getByText('SIMULATOR')).toBeInTheDocument();
    expect(screen.getByText('ESP32')).toBeInTheDocument();
  });

  it('filters LiveActivityFeed by level, type, search, and paginates', () => {
    const logs = Array.from({ length: 30 }, (_, idx) => ({
      id: idx + 1,
      device_id: idx % 2 === 0 ? 'esp32-01' : 'sim-01',
      log_level: idx === 0 ? 'ERROR' : 'INFO',
      event_type: idx === 0 ? 'AI' : 'AUDIO',
      message: idx === 0 ? 'Gemini quota error test' : `Audio chunk processed #${idx}`,
      timestamp: new Date().toISOString(),
    }));

    render(<LiveActivityFeed logs={logs} />);
    expect(screen.getByText('Page 1 of 2')).toBeInTheDocument();

    fireEvent.change(screen.getByPlaceholderText('Search logs...'), {
      target: { value: 'quota' },
    });
    expect(screen.getByText('Gemini quota error test')).toBeInTheDocument();
    expect(screen.queryByText('Audio chunk processed #5')).not.toBeInTheDocument();
  });
});
