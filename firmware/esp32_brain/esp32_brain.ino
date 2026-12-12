/*
 * ============================================================================
 * AI Humanoid Robot V2 - ESP32 Brain Firmware (esp32_brain.ino)
 * ============================================================================
 * Target Board:
 *   ESP32 DevKit V1 (DOIT ESP32-WROOM-32, 240MHz, No PSRAM required)
 *
 * Required Arduino Core & Libraries (Tested Versions):
 *   1. Board Package: esp32 by Espressif Systems v2.0.17
 *      (Uses native <driver/i2s.h> with independent I2S_NUM_0 RX and I2S_NUM_1 TX)
 *   2. WebSockets by Markus Sattler (Links2004) v2.4.1
 *   3. ArduinoJson by Benoit Blanchon v7.2.0 (or v7.x)
 *
 * Audio Protocol:
 *   - Uplink (Mic -> Server):  pcm_s16le, 16000 Hz, 16-bit, Mono
 *   - Downlink (Server -> Spk): pcm_s16le, 16000 Hz, 16-bit, Mono (Direct MAX98357A I2S)
 *   - Binary Frame Header (16 bytes, little-endian):
 *       [0..1]  Magic "AR" (0x41, 0x52)
 *       [2]     Version (1)
 *       [3]     Direction (1 = Uplink, 2 = Downlink)
 *       [4..7]  uint32 CRC32 stream_hash
 *       [8..11] uint32 sequence_number
 *       [12..15] uint32 payload_length
 * ============================================================================
 */

#include <Arduino.h>
#include <WiFi.h>
#include <WebSocketsClient.h>
#include <ArduinoJson.h>
#include <driver/i2s.h>
#include "config.h"

// ----------------------------------------------------------------------------
// Protocol Constants
// ----------------------------------------------------------------------------
static const uint8_t FRAME_MAGIC_0 = 0x41; // 'A'
static const uint8_t FRAME_MAGIC_1 = 0x52; // 'R'
static const uint8_t FRAME_VERSION = 1;
static const uint8_t DIR_UPLINK    = 1;
static const uint8_t DIR_DOWNLINK  = 2;
static const size_t  FRAME_HEADER_SIZE = 16;

// ----------------------------------------------------------------------------
// Robot Half-Duplex Operating States
// ----------------------------------------------------------------------------
enum RobotState {
  STATE_DISCONNECTED,
  STATE_LISTENING,
  STATE_RECORDING,
  STATE_PROCESSING,
  STATE_SPEAKING
};

RobotState currentState = STATE_DISCONNECTED;

// ----------------------------------------------------------------------------
// Globals
// ----------------------------------------------------------------------------
WebSocketsClient webSocket;
HardwareSerial UnoSerial(2);

bool wsAuthenticated = false;
unsigned long lastHeartbeatMs = 0;
unsigned long lastWifiCheckMs = 0;

// Session & Stream tracking
String sessionId;
String activeUplinkStreamId;
uint32_t activeUplinkHash = 0;
uint32_t uplinkSeq = 0;
uint32_t uplinkTotalBytes = 0;

String activeResponseId;
bool playbackStartedReported = false;

// VAD & Audio Buffers
int32_t micRawBuffer[VAD_FRAME_SAMPLES];
int16_t micPcmBuffer[VAD_FRAME_SAMPLES];
int16_t prerollRing[PREROLL_FRAMES][VAD_FRAME_SAMPLES];
uint8_t prerollHead = 0;
bool prerollFull = false;

uint8_t uplinkAccum[WS_UPLINK_CHUNK_BYTES];
size_t uplinkAccumLen = 0;

// Non-blocking Downlink Speaker Ring Buffer (32 KB = ~1.0s @ 16kHz 16-bit mono)
#define SPK_RING_SIZE 32768
uint8_t spkRingBuf[SPK_RING_SIZE];
volatile size_t spkRingHead = 0;
volatile size_t spkRingTail = 0;
volatile size_t spkRingCount = 0;
volatile bool ttsStreamEnded = false;
portMUX_TYPE spkRingMux = portMUX_INITIALIZER_UNLOCKED;

float noiseFloor = 120.0f;
uint8_t activeSpeechFrames = 0;
unsigned long speechStartMs = 0;
unsigned long lastSpeechMs = 0;
unsigned long micResumeAtMs = 0;

// ----------------------------------------------------------------------------
// CRC32 (matches Python zlib.crc32 for stream_hash correlation)
// ----------------------------------------------------------------------------
uint32_t computeCrc32(const char* data, size_t len) {
  uint32_t crc = 0xFFFFFFFF;
  for (size_t i = 0; i < len; i++) {
    crc ^= (uint8_t)data[i];
    for (uint8_t b = 0; b < 8; b++) {
      crc = (crc >> 1) ^ (0xEDB88320 & (-(int32_t)(crc & 1)));
    }
  }
  return ~crc;
}

const char* stateToString(RobotState st) {
  switch (st) {
    case STATE_LISTENING:  return "LISTENING";
    case STATE_RECORDING:  return "LISTENING";
    case STATE_PROCESSING: return "PROCESSING";
    case STATE_SPEAKING:   return "SPEAKING";
    default:               return "IDLE";
  }
}

void sendMotionToUno(const String& cmd) {
  if (cmd.length() == 0) return;
  UnoSerial.print(cmd);
  UnoSerial.print('\n');
  Serial.printf("[UNO TX] %s\n", cmd.c_str());
}

void setSpeakerMute(bool muted) {
  digitalWrite(SPK_SD_MUTE_PIN, muted ? LOW : HIGH);
}

// ----------------------------------------------------------------------------
// I2S Initialization (Separate I2S Peripherals: I2S_NUM_0 RX & I2S_NUM_1 TX)
// ----------------------------------------------------------------------------
bool initMicrophoneI2S() {
  i2s_config_t mic_cfg = {
    .mode = (i2s_mode_t)(I2S_MODE_MASTER | I2S_MODE_RX),
    .sample_rate = AUDIO_SAMPLE_RATE,
    .bits_per_sample = I2S_BITS_PER_SAMPLE_32BIT,
    .channel_format = I2S_CHANNEL_FMT_ONLY_LEFT,
    .communication_format = I2S_COMM_FORMAT_STAND_I2S,
    .intr_alloc_flags = ESP_INTR_FLAG_LEVEL1,
    .dma_buf_count = 8,
    .dma_buf_len = VAD_FRAME_SAMPLES,
    .use_apll = false,
    .tx_desc_auto_clear = false,
    .fixed_mclk = 0
  };

  i2s_pin_config_t mic_pins = {
    .bck_io_num = MIC_I2S_SCK_PIN,
    .ws_io_num = MIC_I2S_WS_PIN,
    .data_out_num = I2S_PIN_NO_CHANGE,
    .data_in_num = MIC_I2S_SD_PIN
  };

  if (i2s_driver_install(MIC_I2S_PORT, &mic_cfg, 0, NULL) != ESP_OK) {
    Serial.println("[ERR] Failed to install I2S_NUM_0 (INMP441)");
    return false;
  }
  if (i2s_set_pin(MIC_I2S_PORT, &mic_pins) != ESP_OK) {
    Serial.println("[ERR] Failed to set I2S_NUM_0 pins");
    return false;
  }
  i2s_zero_dma_buffer(MIC_I2S_PORT);
  Serial.println("[I2S] INMP441 microphone initialized on I2S_NUM_0");
  return true;
}

bool initSpeakerI2S() {
  pinMode(SPK_SD_MUTE_PIN, OUTPUT);
  setSpeakerMute(true); // Muted during idle/listening to prevent feedback

  i2s_config_t spk_cfg = {
    .mode = (i2s_mode_t)(I2S_MODE_MASTER | I2S_MODE_TX),
    .sample_rate = AUDIO_SAMPLE_RATE,
    .bits_per_sample = I2S_BITS_PER_SAMPLE_16BIT,
    .channel_format = I2S_CHANNEL_FMT_ONLY_LEFT,
    .communication_format = I2S_COMM_FORMAT_STAND_I2S,
    .intr_alloc_flags = ESP_INTR_FLAG_LEVEL1,
    .dma_buf_count = 8,
    .dma_buf_len = 512,
    .use_apll = false,
    .tx_desc_auto_clear = true,
    .fixed_mclk = 0
  };

  i2s_pin_config_t spk_pins = {
    .bck_io_num = SPK_I2S_BCLK_PIN,
    .ws_io_num = SPK_I2S_LRC_PIN,
    .data_out_num = SPK_I2S_DIN_PIN,
    .data_in_num = I2S_PIN_NO_CHANGE
  };

  if (i2s_driver_install(SPK_I2S_PORT, &spk_cfg, 0, NULL) != ESP_OK) {
    Serial.println("[ERR] Failed to install I2S_NUM_1 (MAX98357A)");
    return false;
  }
  if (i2s_set_pin(SPK_I2S_PORT, &spk_pins) != ESP_OK) {
    Serial.println("[ERR] Failed to set I2S_NUM_1 pins");
    return false;
  }
  i2s_zero_dma_buffer(SPK_I2S_PORT);
  Serial.println("[I2S] MAX98357A amplifier initialized on I2S_NUM_1");
  return true;
}

// ----------------------------------------------------------------------------
// Binary Frame Transmission Helper
// ----------------------------------------------------------------------------
void sendBinaryAudioChunk(const uint8_t* pcmData, size_t pcmLen) {
  if (!wsAuthenticated || pcmLen == 0) return;

  uint8_t packet[FRAME_HEADER_SIZE + WS_UPLINK_CHUNK_BYTES];
  if (pcmLen > WS_UPLINK_CHUNK_BYTES) pcmLen = WS_UPLINK_CHUNK_BYTES;

  packet[0] = FRAME_MAGIC_0;
  packet[1] = FRAME_MAGIC_1;
  packet[2] = FRAME_VERSION;
  packet[3] = DIR_UPLINK;

  uint32_t h = activeUplinkHash;
  uint32_t seq = uplinkSeq++;
  uint32_t len32 = (uint32_t)pcmLen;

  memcpy(&packet[4],  &h,     4);
  memcpy(&packet[8],  &seq,   4);
  memcpy(&packet[12], &len32, 4);
  memcpy(&packet[FRAME_HEADER_SIZE], pcmData, pcmLen);

  webSocket.sendBIN(packet, FRAME_HEADER_SIZE + pcmLen);
  uplinkTotalBytes += pcmLen;
}

void queuePcmForUplink(const int16_t* samples, size_t sampleCount) {
  const uint8_t* raw = (const uint8_t*)samples;
  size_t bytesLeft = sampleCount * sizeof(int16_t);
  size_t offset = 0;

  while (bytesLeft > 0) {
    size_t space = WS_UPLINK_CHUNK_BYTES - uplinkAccumLen;
    size_t toCopy = (bytesLeft < space) ? bytesLeft : space;
    memcpy(uplinkAccum + uplinkAccumLen, raw + offset, toCopy);
    uplinkAccumLen += toCopy;
    offset += toCopy;
    bytesLeft -= toCopy;

    if (uplinkAccumLen == WS_UPLINK_CHUNK_BYTES) {
      sendBinaryAudioChunk(uplinkAccum, uplinkAccumLen);
      uplinkAccumLen = 0;
    }
  }
}

void flushRemainingUplink() {
  if (uplinkAccumLen > 0) {
    sendBinaryAudioChunk(uplinkAccum, uplinkAccumLen);
    uplinkAccumLen = 0;
  }
}

// ----------------------------------------------------------------------------
// Control JSON Messages
// ----------------------------------------------------------------------------
void sendHeartbeat() {
  if (!wsAuthenticated) return;
  JsonDocument doc;
  doc["type"] = "heartbeat";
  doc["wifi_signal"] = WiFi.RSSI();
  doc["firmware_version"] = FIRMWARE_VERSION;
  doc["operating_state"] = stateToString(currentState);
  String out;
  serializeJson(doc, out);
  webSocket.sendTXT(out);
}

void sendPlaybackStatus(const String& responseId, const char* statusStr, const char* detail = nullptr) {
  if (!wsAuthenticated || responseId.length() == 0) return;
  JsonDocument doc;
  doc["type"] = "playback_status";
  doc["response_id"] = responseId;
  doc["status"] = statusStr;
  if (detail != nullptr) doc["detail"] = detail;
  String out;
  serializeJson(doc, out);
  webSocket.sendTXT(out);
}

void startVoiceStream() {
  activeUplinkStreamId = String(DEVICE_ID) + "-" + String(millis());
  activeUplinkHash = computeCrc32(activeUplinkStreamId.c_str(), activeUplinkStreamId.length());
  uplinkSeq = 0;
  uplinkTotalBytes = 0;
  uplinkAccumLen = 0;

  JsonDocument doc;
  doc["type"] = "audio_start";
  doc["session_id"] = sessionId;
  doc["stream_id"] = activeUplinkStreamId;
  doc["audio_format"] = "pcm_s16le";
  doc["sample_rate"] = AUDIO_SAMPLE_RATE;
  doc["bit_depth"] = AUDIO_BITS_PER_SAMPLE;
  doc["channels"] = AUDIO_CHANNELS;
  String out;
  serializeJson(doc, out);
  webSocket.sendTXT(out);

  // Flush pre-roll ring buffer so initial syllables are preserved
  uint8_t count = prerollFull ? PREROLL_FRAMES : prerollHead;
  uint8_t startIdx = prerollFull ? prerollHead : 0;
  for (uint8_t i = 0; i < count; i++) {
    uint8_t idx = (startIdx + i) % PREROLL_FRAMES;
    queuePcmForUplink(prerollRing[idx], VAD_FRAME_SAMPLES);
  }
  prerollHead = 0;
  prerollFull = false;

  currentState = STATE_RECORDING;
  speechStartMs = millis();
  lastSpeechMs = speechStartMs;
  Serial.printf("[VAD] Speech started -> stream %s\n", activeUplinkStreamId.c_str());
}

void endVoiceStream() {
  flushRemainingUplink();

  JsonDocument doc;
  doc["type"] = "audio_end";
  doc["session_id"] = sessionId;
  doc["stream_id"] = activeUplinkStreamId;
  doc["total_chunks"] = uplinkSeq;
  doc["total_bytes"] = uplinkTotalBytes;
  String out;
  serializeJson(doc, out);
  webSocket.sendTXT(out);

  currentState = STATE_PROCESSING;
  sendMotionToUno("HEAD_NOD");
  Serial.printf("[VAD] Speech ended -> sent %u chunks (%u bytes)\n", uplinkSeq, uplinkTotalBytes);
}

// ----------------------------------------------------------------------------
// WebSocket Event Handler
// ----------------------------------------------------------------------------
void resetSpeakerRing() {
  portENTER_CRITICAL(&spkRingMux);
  spkRingHead = 0;
  spkRingTail = 0;
  spkRingCount = 0;
  ttsStreamEnded = false;
  portEXIT_CRITICAL(&spkRingMux);
}

size_t pushSpeakerRing(const uint8_t* data, size_t len) {
  size_t pushed = 0;
  portENTER_CRITICAL(&spkRingMux);
  while (pushed < len && spkRingCount < SPK_RING_SIZE) {
    spkRingBuf[spkRingHead] = data[pushed++];
    spkRingHead = (spkRingHead + 1) % SPK_RING_SIZE;
    spkRingCount++;
  }
  portEXIT_CRITICAL(&spkRingMux);
  return pushed;
}

void speakerPlaybackTask(void* param) {
  uint8_t outChunk[512];
  for (;;) {
    size_t toRead = 0;
    portENTER_CRITICAL(&spkRingMux);
    while (toRead < sizeof(outChunk) && spkRingCount > 0) {
      outChunk[toRead++] = spkRingBuf[spkRingTail];
      spkRingTail = (spkRingTail + 1) % SPK_RING_SIZE;
      spkRingCount--;
    }
    portEXIT_CRITICAL(&spkRingMux);

    if (toRead > 0) {
      size_t bytesWritten = 0;
      i2s_write(SPK_I2S_PORT, outChunk, toRead, &bytesWritten, 50 / portTICK_PERIOD_MS);
    } else {
      if (currentState == STATE_SPEAKING && ttsStreamEnded) {
        // Ring drained completely after tts_end -> finish playback cleanly
        vTaskDelay(140 / portTICK_PERIOD_MS);
        i2s_zero_dma_buffer(SPK_I2S_PORT);
        setSpeakerMute(true);
        sendMotionToUno("SPEAK_STOP");
        sendMotionToUno("IDLE");
        sendPlaybackStatus(activeResponseId, "completed");
        i2s_zero_dma_buffer(MIC_I2S_PORT);
        micResumeAtMs = millis() + ECHO_GUARD_DELAY_MS;
        currentState = STATE_LISTENING;
        activeSpeechFrames = 0;
        ttsStreamEnded = false;
        Serial.println("[TTS] Playback completed. Resuming microphone listening.");
      }
      vTaskDelay(5 / portTICK_PERIOD_MS);
    }
  }
}

void handleServerJson(const uint8_t* payload, size_t length) {
  JsonDocument doc;
  DeserializationError err = deserializeJson(doc, payload, length);
  if (err) {
    Serial.printf("[WS] JSON parse error: %s\n", err.c_str());
    return;
  }

  const char* msgType = doc["type"] | "";

  if (strcmp(msgType, "auth_ok") == 0) {
    wsAuthenticated = true;
    currentState = STATE_LISTENING;
    micResumeAtMs = millis() + 400;
    Serial.println("[WS] Authenticated! Continuous listening active.");
    sendHeartbeat();
    sendMotionToUno("IDLE");
  }
  else if (strcmp(msgType, "tts_start") == 0) {
    activeResponseId = String(doc["response_id"] | "");
    playbackStartedReported = false;
    resetSpeakerRing();
    currentState = STATE_SPEAKING;
    setSpeakerMute(false);
    i2s_zero_dma_buffer(SPK_I2S_PORT);
    sendMotionToUno(doc["motion_command"] | "SPEAK_START");
    sendPlaybackStatus(activeResponseId, "received");
    Serial.printf("[TTS] Receiving response %s (%d bytes)\n",
                  activeResponseId.c_str(), (int)(doc["total_bytes"] | 0));
  }
  else if (strcmp(msgType, "tts_end") == 0) {
    ttsStreamEnded = true;
    Serial.println("[TTS] Stream end received; draining playback ring...");
  }
  else if (strcmp(msgType, "resume_listening") == 0) {
    resetSpeakerRing();
    setSpeakerMute(true);
    i2s_zero_dma_buffer(MIC_I2S_PORT);
    micResumeAtMs = millis() + ECHO_GUARD_DELAY_MS;
    currentState = STATE_LISTENING;
    activeSpeechFrames = 0;
    sendMotionToUno("IDLE");
    Serial.println("[SYS] Resuming listening.");
  }
  else if (strcmp(msgType, "motion_command") == 0) {
    sendMotionToUno(String(doc["command"] | "IDLE"));
  }
  else if (strcmp(msgType, "pipeline_error") == 0 || strcmp(msgType, "error") == 0) {
    Serial.printf("[ERR] Server reported: %s\n", doc["detail"] | "unknown error");
  }
}

void handleServerBinary(const uint8_t* payload, size_t length) {
  if (length <= FRAME_HEADER_SIZE) return;
  if (payload[0] != FRAME_MAGIC_0 || payload[1] != FRAME_MAGIC_1) return;
  if (payload[2] != FRAME_VERSION || payload[3] != DIR_DOWNLINK) return;

  uint32_t pcmLen = 0;
  memcpy(&pcmLen, &payload[12], 4);
  if (FRAME_HEADER_SIZE + pcmLen > length) return;

  if (!playbackStartedReported) {
    playbackStartedReported = true;
    sendPlaybackStatus(activeResponseId, "playing");
  }

  const uint8_t* pcmPtr = payload + FRAME_HEADER_SIZE;
  size_t offset = 0;
  unsigned long waitStart = millis();
  while (offset < pcmLen && (millis() - waitStart < 400)) {
    size_t written = pushSpeakerRing(pcmPtr + offset, pcmLen - offset);
    offset += written;
    if (offset < pcmLen) {
      delay(4);
    }
  }
}

void onWebSocketEvent(WStype_t type, uint8_t* payload, size_t length) {
  switch (type) {
    case WStype_DISCONNECTED:
      wsAuthenticated = false;
      currentState = STATE_DISCONNECTED;
      setSpeakerMute(true);
      Serial.println("[WS] Disconnected from server. Reconnecting...");
      break;

    case WStype_CONNECTED: {
      Serial.println("[WS] Socket connected. Sending auth handshake...");
      JsonDocument authDoc;
      authDoc["type"] = "auth";
      authDoc["token"] = DEVICE_API_TOKEN;
      String out;
      serializeJson(authDoc, out);
      webSocket.sendTXT(out);
      break;
    }

    case WStype_TEXT:
      handleServerJson(payload, length);
      break;

    case WStype_BIN:
      handleServerBinary(payload, length);
      break;

    case WStype_ERROR:
      Serial.println("[WS] WebSocket transport error.");
      break;

    default:
      break;
  }
}

// ----------------------------------------------------------------------------
// Wi-Fi Connection & Reconnection
// ----------------------------------------------------------------------------
void connectWiFi() {
  if (WiFi.status() == WL_CONNECTED) return;

  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  Serial.printf("[WIFI] Connecting to %s", WIFI_SSID);

  unsigned long startAttempt = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - startAttempt < 20000) {
    delay(400);
    Serial.print('.');
  }
  Serial.println();

  if (WiFi.status() == WL_CONNECTED) {
    Serial.printf("[WIFI] Connected! IP=%s RSSI=%d dBm\n",
                  WiFi.localIP().toString().c_str(), WiFi.RSSI());
  } else {
    Serial.println("[WIFI] Connection attempt timed out; will retry.");
  }
}

// ----------------------------------------------------------------------------
// Continuous Microphone Capture & VAD Processing
// ----------------------------------------------------------------------------
void processMicrophoneFrame() {
  if (!wsAuthenticated) return;
  if (currentState == STATE_PROCESSING || currentState == STATE_SPEAKING) {
    // Half-duplex: drain I2S RX silently without buffering or transmitting
    size_t bytesRead = 0;
    i2s_read(MIC_I2S_PORT, micRawBuffer, sizeof(micRawBuffer), &bytesRead, 0);
    return;
  }
  if (millis() < micResumeAtMs) {
    size_t bytesRead = 0;
    i2s_read(MIC_I2S_PORT, micRawBuffer, sizeof(micRawBuffer), &bytesRead, 0);
    return;
  }

  size_t bytesRead = 0;
  esp_err_t res = i2s_read(MIC_I2S_PORT, micRawBuffer, sizeof(micRawBuffer), &bytesRead, 10 / portTICK_PERIOD_MS);
  if (res != ESP_OK || bytesRead < sizeof(micRawBuffer)) return;

  // Convert 24-bit-in-32-bit INMP441 samples to 16-bit PCM & compute DC-removed energy
  int64_t sumRaw = 0;
  for (int i = 0; i < VAD_FRAME_SAMPLES; i++) {
    int32_t s = micRawBuffer[i] >> 14; // +12 dB scaling for INMP441
    if (s > 32767) s = 32767;
    if (s < -32768) s = -32768;
    micPcmBuffer[i] = (int16_t)s;
    sumRaw += s;
  }

  int32_t dcMean = (int32_t)(sumRaw / VAD_FRAME_SAMPLES);
  uint64_t absSum = 0;
  for (int i = 0; i < VAD_FRAME_SAMPLES; i++) {
    int32_t centered = (int32_t)micPcmBuffer[i] - dcMean;
    if (centered > 32767) centered = 32767;
    if (centered < -32768) centered = -32768;
    micPcmBuffer[i] = (int16_t)centered;
    absSum += (centered < 0) ? -centered : centered;
  }

  float energy = (float)absSum / VAD_FRAME_SAMPLES;
  float threshold = max((float)VAD_MIN_THRESHOLD, noiseFloor + (float)VAD_NOISE_MARGIN);
  bool speechDetected = (energy > threshold);

  if (currentState == STATE_LISTENING) {
    // Store in pre-roll ring buffer
    memcpy(prerollRing[prerollHead], micPcmBuffer, sizeof(micPcmBuffer));
    prerollHead = (prerollHead + 1) % PREROLL_FRAMES;
    if (prerollHead == 0) prerollFull = true;

    if (speechDetected) {
      activeSpeechFrames++;
      if (activeSpeechFrames >= VAD_START_FRAMES) {
        activeSpeechFrames = 0;
        startVoiceStream();
      }
    } else {
      activeSpeechFrames = 0;
      // Slowly adapt noise floor when quiet
      noiseFloor = (noiseFloor * 0.98f) + (energy * 0.02f);
    }
  }
  else if (currentState == STATE_RECORDING) {
    queuePcmForUplink(micPcmBuffer, VAD_FRAME_SAMPLES);
    unsigned long now = millis();

    if (speechDetected) {
      lastSpeechMs = now;
    }

    if ((now - lastSpeechMs >= VAD_SILENCE_TIMEOUT_MS) ||
        (now - speechStartMs >= MAX_RECORDING_MS)) {
      endVoiceStream();
    }
  }
}

// ----------------------------------------------------------------------------
// Setup & Main Loop
// ----------------------------------------------------------------------------
void setup() {
  Serial.begin(115200);
  delay(300);
  Serial.println("\n=== AI Humanoid Robot V2 - ESP32 Brain Starting ===");

  UnoSerial.begin(UNO_UART_BAUD, SERIAL_8N1, UNO_UART_RX_PIN, UNO_UART_TX_PIN);
  sessionId = String(DEVICE_ID) + "-session-" + String((uint32_t)ESP.getEfuseMac(), HEX);

  if (!initMicrophoneI2S() || !initSpeakerI2S()) {
    Serial.println("[FATAL] I2S initialization failed. Check wiring.");
  }

  xTaskCreatePinnedToCore(
      speakerPlaybackTask,
      "SpkPlayback",
      4096,
      NULL,
      2,
      NULL,
      0);

  connectWiFi();

  String wsPath = String("/ws/device/") + DEVICE_ID;
  String extraHeaders = String("X-Device-Token: ") + DEVICE_API_TOKEN;
  webSocket.setExtraHeaders(extraHeaders.c_str());
  webSocket.setReconnectInterval(3000);
  webSocket.enableHeartbeat(20000, 5000, 2);
  webSocket.onEvent(onWebSocketEvent);

#if USE_SSL
  webSocket.beginSSL(SERVER_HOST, SERVER_PORT, wsPath.c_str());
  Serial.printf("[WS] Connecting (WSS) to %s:%d%s\n", SERVER_HOST, SERVER_PORT, wsPath.c_str());
#else
  webSocket.begin(SERVER_HOST, SERVER_PORT, wsPath.c_str());
  Serial.printf("[WS] Connecting (WS) to %s:%d%s\n", SERVER_HOST, SERVER_PORT, wsPath.c_str());
#endif
}

void loop() {
  unsigned long now = millis();

  if (now - lastWifiCheckMs > 10000) {
    lastWifiCheckMs = now;
    if (WiFi.status() != WL_CONNECTED) {
      connectWiFi();
    }
  }

  webSocket.loop();
  processMicrophoneFrame();

  if (wsAuthenticated && (now - lastHeartbeatMs >= HEARTBEAT_INTERVAL_MS)) {
    lastHeartbeatMs = now;
    sendHeartbeat();
  }

  // Forward any UNO acknowledgements to USB Serial Monitor
  while (UnoSerial.available()) {
    String ack = UnoSerial.readStringUntil('\n');
    ack.trim();
    if (ack.length() > 0) {
      Serial.printf("[UNO RX] %s\n", ack.c_str());
    }
  }
}
