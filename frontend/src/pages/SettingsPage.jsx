import React, { useEffect, useState } from 'react';
import { CheckCircle2, Save, Sparkles } from 'lucide-react';
import { api } from '../services/api';

export default function SettingsPage() {
  const [form, setForm] = useState(null);
  const [saving, setSaving] = useState(false);
  const [savedMsg, setSavedMsg] = useState('');
  const [errorMsg, setErrorMsg] = useState('');
  const [geminiTest, setGeminiTest] = useState(null);
  const [testingGemini, setTestingGemini] = useState(false);

  useEffect(() => {
    api.getSettings().then(setForm).catch(() => setErrorMsg('Failed to load settings.'));
  }, []);

  const handleSave = async (e) => {
    e.preventDefault();
    setSaving(true);
    setSavedMsg('');
    setErrorMsg('');
    try {
      const updated = await api.updateSettings({
        robot_system_prompt: form.robot_system_prompt,
        stt_provider: form.stt_provider,
        tts_provider: form.tts_provider,
        tts_voice_en: form.tts_voice_en,
        tts_voice_hi: form.tts_voice_hi,
        tts_speaking_rate: form.tts_speaking_rate,
        audio_retention_enabled: form.audio_retention_enabled,
        audio_retention_seconds: Number(form.audio_retention_seconds),
        operating_mode: form.operating_mode,
      });
      setForm(updated);
      setSavedMsg('Settings saved to database.');
    } catch (err) {
      setErrorMsg(err?.response?.data?.detail || 'Failed to save configuration.');
    } finally {
      setSaving(false);
    }
  };

  const handleTestGemini = async () => {
    setTestingGemini(true);
    try {
      const res = await api.testGemini();
      setGeminiTest(res);
    } finally {
      setTestingGemini(false);
    }
  };

  if (!form) {
    return <div className="p-6 text-sm text-[#64748B]">Loading settings...</div>;
  }

  return (
    <div className="max-w-3xl space-y-6">
      {/* Gemini Status Banner */}
      <div className="rounded-2xl bg-[#FFFFFF] dark:bg-[#0F1624] border border-[#E2E8F0] dark:border-[#1E293B] p-5 flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <Sparkles className="w-4 h-4 text-[#10B981]" />
            <h3 className="text-sm font-semibold">Google Gemini AI Integration</h3>
          </div>
          <p className="text-xs text-[#64748B] dark:text-[#94A3B8] mt-1">
            Model: <strong>{form.gemini_model}</strong> • Key Configured:{' '}
            <strong>{form.gemini_configured ? 'Yes (via server env)' : 'No'}</strong>
          </p>
          {geminiTest && (
            <p className={`text-xs mt-1.5 ${geminiTest.ok ? 'text-[#10B981]' : 'text-rose-500'}`}>
              {geminiTest.ok ? `Connected: ${geminiTest.detail}` : `Error: ${geminiTest.detail}`}
            </p>
          )}
        </div>
        <button
          onClick={handleTestGemini}
          disabled={testingGemini}
          className="px-4 py-2 rounded-xl bg-emerald-500/15 text-[#059669] dark:text-[#10B981] text-xs font-semibold hover:bg-emerald-500/25 disabled:opacity-50"
        >
          {testingGemini ? 'Testing...' : 'Test Gemini Connection'}
        </button>
      </div>

      {/* Settings Form */}
      <form
        onSubmit={handleSave}
        className="rounded-2xl bg-[#FFFFFF] dark:bg-[#0F1624] border border-[#E2E8F0] dark:border-[#1E293B] p-6 space-y-5"
      >
        <div>
          <label className="block text-xs font-semibold mb-1.5">Robot Personality System Prompt</label>
          <textarea
            rows={4}
            required
            value={form.robot_system_prompt}
            onChange={(e) => setForm({ ...form, robot_system_prompt: e.target.value })}
            className="w-full px-3.5 py-2.5 rounded-xl bg-[#F8FAFC] dark:bg-[#090D16] border border-[#E2E8F0] dark:border-[#1E293B] text-sm"
          />
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div>
            <label className="block text-xs font-semibold mb-1.5">Speech-to-Text Provider</label>
            <select
              value={form.stt_provider}
              onChange={(e) => setForm({ ...form, stt_provider: e.target.value })}
              className="w-full px-3 py-2 rounded-xl bg-[#F8FAFC] dark:bg-[#090D16] border border-[#E2E8F0] dark:border-[#1E293B] text-sm"
            >
              <option value="auto">Auto (Fast SpeechRecognition + Gemini Fallback)</option>
              <option value="gemini">Gemini Multimodal (High-Accuracy Hindi/English)</option>
              <option value="google_cloud">Google Cloud STT (Fast Bilingual)</option>
              <option value="speech_recognition">SpeechRecognition Only</option>
            </select>
          </div>

          <div>
            <label className="block text-xs font-semibold mb-1.5">Operating Mode</label>
            <select
              value={form.operating_mode}
              onChange={(e) => setForm({ ...form, operating_mode: e.target.value })}
              className="w-full px-3 py-2 rounded-xl bg-[#F8FAFC] dark:bg-[#090D16] border border-[#E2E8F0] dark:border-[#1E293B] text-sm"
            >
              <option value="CONTINUOUS_HALF_DUPLEX">Continuous Half-Duplex (Auto VAD)</option>
              <option value="MANUAL_TRIGGER">Manual Trigger</option>
              <option value="STANDBY">Standby</option>
            </select>
          </div>

          <div>
            <label className="block text-xs font-semibold mb-1.5">English Edge TTS Voice</label>
            <input
              type="text"
              value={form.tts_voice_en}
              onChange={(e) => setForm({ ...form, tts_voice_en: e.target.value })}
              className="w-full px-3 py-2 rounded-xl bg-[#F8FAFC] dark:bg-[#090D16] border border-[#E2E8F0] dark:border-[#1E293B] text-sm"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold mb-1.5">Hindi Edge TTS Voice</label>
            <input
              type="text"
              value={form.tts_voice_hi}
              onChange={(e) => setForm({ ...form, tts_voice_hi: e.target.value })}
              className="w-full px-3 py-2 rounded-xl bg-[#F8FAFC] dark:bg-[#090D16] border border-[#E2E8F0] dark:border-[#1E293B] text-sm"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold mb-1.5">Speaking Rate (e.g. +0%, +10%, -10%)</label>
            <input
              type="text"
              pattern="^[+\-]\d{1,3}%$"
              value={form.tts_speaking_rate}
              onChange={(e) => setForm({ ...form, tts_speaking_rate: e.target.value })}
              className="w-full px-3 py-2 rounded-xl bg-[#F8FAFC] dark:bg-[#090D16] border border-[#E2E8F0] dark:border-[#1E293B] text-sm"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold mb-1.5">Ephemeral Audio TTL (seconds)</label>
            <input
              type="number"
              min={60}
              max={86400}
              value={form.audio_retention_seconds}
              onChange={(e) => setForm({ ...form, audio_retention_seconds: e.target.value })}
              className="w-full px-3 py-2 rounded-xl bg-[#F8FAFC] dark:bg-[#090D16] border border-[#E2E8F0] dark:border-[#1E293B] text-sm"
            />
          </div>
        </div>

        <label className="flex items-center gap-2.5 text-sm cursor-pointer">
          <input
            type="checkbox"
            checked={form.audio_retention_enabled}
            onChange={(e) => setForm({ ...form, audio_retention_enabled: e.target.checked })}
            className="rounded border-slate-400 text-[#10B981]"
          />
          <span>Temporarily retain audio files on server until TTL expires</span>
        </label>

        <div className="flex items-center justify-between pt-2">
          {errorMsg ? (
            <span className="text-xs text-rose-500">{errorMsg}</span>
          ) : savedMsg ? (
            <span className="inline-flex items-center gap-1.5 text-xs text-[#10B981]">
              <CheckCircle2 className="w-4 h-4" />
              {savedMsg}
            </span>
          ) : (
            <span />
          )}
          <button
            type="submit"
            disabled={saving}
            className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-[#059669] hover:bg-[#10B981] text-white text-sm font-semibold disabled:opacity-50"
          >
            <Save className="w-4 h-4" />
            {saving ? 'Saving...' : 'Save Configuration'}
          </button>
        </div>
      </form>
    </div>
  );
}
