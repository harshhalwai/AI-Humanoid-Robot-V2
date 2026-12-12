import React, { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react';
import { api } from '../services/api';
import { DashboardWebSocketClient } from '../services/wsClient';
import { useAuth } from './AuthContext';

const RobotContext = createContext(null);

export function RobotProvider({ children }) {
  const { token, isAuthenticated } = useAuth();
  const [overview, setOverview] = useState(null);
  const [devices, setDevices] = useState([]);
  const [messages, setMessages] = useState([]);
  const [logs, setLogs] = useState([]);
  const [notifications, setNotifications] = useState([]);
  const [wsConnected, setWsConnected] = useState(false);
  const [pipelineState, setPipelineState] = useState({
    incomingAudio: 'IDLE',
    sttStatus: 'IDLE',
    outgoingAudio: 'IDLE',
    playbackStatus: 'IDLE',
    lastFormat: 'pcm_s16le / 16kHz',
    lastDuration: null,
    activeDeviceId: null,
  });

  const wsClientRef = useRef(null);

  const refreshOverview = useCallback(async () => {
    try {
      const data = await api.getOverview();
      setOverview(data);
    } catch {
      // handled by axios interceptor
    }
  }, []);

  const refreshDevices = useCallback(async () => {
    try {
      const data = await api.getDevices();
      setDevices(data);
    } catch {
      // ignore
    }
  }, []);

  const refreshActivity = useCallback(async () => {
    try {
      const data = await api.getActivity({ limit: 80 });
      setLogs(data.logs || []);
      setMessages(data.recent_messages || []);
    } catch {
      // ignore
    }
  }, []);

  const refreshAll = useCallback(async () => {
    await Promise.all([refreshOverview(), refreshDevices(), refreshActivity()]);
  }, [refreshOverview, refreshDevices, refreshActivity]);

  const handleWsEvent = useCallback(
    (payload) => {
      const { event, device_id, data = {}, timestamp } = payload;

      if (data.log) {
        setLogs((prev) => [data.log, ...prev].slice(0, 200));
        setNotifications((prev) => [
          {
            id: `${data.log.id}-${timestamp}`,
            event,
            message: data.log.message,
            level: data.log.log_level,
            device_id,
            timestamp,
          },
          ...prev,
        ].slice(0, 25));
      }

      if (data.device) {
        setDevices((prev) => {
          const exists = prev.some((d) => d.device_id === data.device.device_id);
          if (!exists) return [data.device, ...prev];
          return prev.map((d) => (d.device_id === data.device.device_id ? data.device : d));
        });
      }

      if (data.message) {
        setMessages((prev) => {
          const exists = prev.some((m) => m.id === data.message.id);
          if (exists) {
            return prev.map((m) => (m.id === data.message.id ? data.message : m));
          }
          return [...prev, data.message].slice(-120);
        });
      }

      // Update live audio monitor telemetry
      switch (event) {
        case 'VOICE_RECEIVED':
          setPipelineState((prev) => ({
            ...prev,
            incomingAudio: 'RECEIVED',
            sttStatus: 'QUEUED',
            outgoingAudio: 'WAITING',
            playbackStatus: 'IDLE',
            lastDuration: data.duration ?? prev.lastDuration,
            lastFormat: data.format || prev.lastFormat,
            activeDeviceId: device_id,
          }));
          break;
        case 'TRANSCRIPTION_STARTED':
          setPipelineState((prev) => ({ ...prev, sttStatus: 'TRANSCRIBING' }));
          break;
        case 'TRANSCRIPTION_COMPLETED':
          setPipelineState((prev) => ({ ...prev, sttStatus: 'COMPLETED' }));
          refreshOverview();
          break;
        case 'TRANSCRIPTION_FAILED':
        case 'TRANSCRIPTION_EMPTY':
          setPipelineState((prev) => ({ ...prev, sttStatus: 'FAILED', incomingAudio: 'IDLE' }));
          break;
        case 'AI_PROCESSING':
          setPipelineState((prev) => ({ ...prev, outgoingAudio: 'GENERATING_AI' }));
          break;
        case 'AI_RESPONSE_GENERATED':
          setPipelineState((prev) => ({ ...prev, outgoingAudio: 'GENERATING_TTS' }));
          refreshOverview();
          break;
        case 'AUDIO_GENERATED':
          setPipelineState((prev) => ({
            ...prev,
            outgoingAudio: 'GENERATED',
            lastDuration: data.duration ?? prev.lastDuration,
          }));
          break;
        case 'AUDIO_SENT':
          setPipelineState((prev) => ({
            ...prev,
            outgoingAudio: 'SENT',
            playbackStatus: 'STREAMED_TO_ESP32',
          }));
          setMessages((prev) =>
            prev.map((m) => (m.response_id === data.response_id ? { ...m, audio_status: 'SENT' } : m))
          );
          break;
        case 'PLAYBACK_STATUS':
        case 'PLAYBACK_COMPLETED':
        case 'PLAYBACK_FAILED':
          setPipelineState((prev) => ({
            ...prev,
            playbackStatus: data.audio_status || event,
          }));
          if (data.response_id) {
            setMessages((prev) =>
              prev.map((m) =>
                m.response_id === data.response_id ? { ...m, audio_status: data.audio_status } : m
              )
            );
          }
          if (device_id && data.operating_state) {
            setDevices((prev) =>
              prev.map((d) =>
                d.device_id === device_id ? { ...d, operating_state: data.operating_state } : d
              )
            );
          }
          break;
        case 'DEVICE_CONNECTED':
        case 'DEVICE_DISCONNECTED':
        case 'DEVICE_REGISTERED':
        case 'SETTINGS_UPDATED':
          refreshOverview();
          break;
        default:
          break;
      }
    },
    [refreshOverview]
  );

  useEffect(() => {
    if (!isAuthenticated || !token) {
      wsClientRef.current?.disconnect();
      return;
    }

    refreshAll();
    const client = new DashboardWebSocketClient({
      onEvent: handleWsEvent,
      onStatusChange: setWsConnected,
    });
    wsClientRef.current = client;
    client.connect(token);

    const pollTimer = setInterval(refreshOverview, 15000);
    return () => {
      clearInterval(pollTimer);
      client.disconnect();
    };
  }, [isAuthenticated, token, refreshAll, refreshOverview, handleWsEvent]);

  const sendMotionCommand = (deviceId, command) => {
    return wsClientRef.current?.sendCommand({
      type: 'motion_command',
      device_id: deviceId,
      command,
    });
  };

  return (
    <RobotContext.Provider
      value={{
        overview,
        devices,
        messages,
        logs,
        notifications,
        wsConnected,
        pipelineState,
        refreshAll,
        refreshDevices,
        refreshOverview,
        refreshActivity,
        sendMotionCommand,
        clearNotifications: () => setNotifications([]),
      }}
    >
      {children}
    </RobotContext.Provider>
  );
}

export function useRobot() {
  return useContext(RobotContext);
}
