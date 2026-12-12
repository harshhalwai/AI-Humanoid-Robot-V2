#ifndef ESP32_BRAIN_CONFIG_H
#define ESP32_BRAIN_CONFIG_H

// ============================================================================
// AI Humanoid Robot V2 - ESP32 DevKit V1 (ESP32-WROOM-32) Configuration
// Fill in your Wi-Fi, Render/Local Server, and Device Token before flashing.
// NEVER commit real tokens to public repositories.
// ============================================================================

// Wi-Fi Credentials
#define WIFI_SSID               "YOUR_WIFI_SSID"
#define WIFI_PASSWORD           "YOUR_WIFI_PASSWORD"

// Server Configuration
// For Render production: USE_SSL = 1, SERVER_HOST = "your-app.onrender.com", SERVER_PORT = 443
// For local LAN testing: USE_SSL = 0, SERVER_HOST = "192.168.1.100",       SERVER_PORT = 8000
#define USE_SSL                 1
#define SERVER_HOST             "your-backend.onrender.com"
#define SERVER_PORT             443

// Device Credentials (generated via Dashboard -> Register Device)
#define DEVICE_ID               "esp32-robot-01"
#define DEVICE_API_TOKEN        "PASTE_DEVICE_API_TOKEN_HERE"
#define FIRMWARE_VERSION        "2.0.0"

// ----------------------------------------------------------------------------
// GPIO Pin Mapping (Verified for 30-pin & 38-pin ESP32 DevKit V1)
// Avoids SPI flash pins (6-11) and strapping pins (0, 2, 12, 15).
// ----------------------------------------------------------------------------

// INMP441 Digital I2S Microphone -> I2S_NUM_0 (RX)
#define MIC_I2S_PORT            I2S_NUM_0
#define MIC_I2S_SCK_PIN         26   // BCLK / SCK
#define MIC_I2S_WS_PIN          25   // LRCLK / WS
#define MIC_I2S_SD_PIN          33   // DOUT from INMP441 -> ESP32 RX

// MAX98357A Digital I2S Amplifier -> I2S_NUM_1 (TX)
#define SPK_I2S_PORT            I2S_NUM_1
#define SPK_I2S_BCLK_PIN        27   // BCLK
#define SPK_I2S_LRC_PIN         14   // LRC / LRCLK
#define SPK_I2S_DIN_PIN         22   // DIN
#define SPK_SD_MUTE_PIN         21   // Shutdown control: HIGH = Active, LOW = Muted

// UART2 Communication to Arduino UNO R3 (9600 baud)
// IMPORTANT: UNO TX (5V) -> Voltage Divider (1k/2k) -> ESP32 RX2 (GPIO 16)
#define UNO_UART_RX_PIN         16
#define UNO_UART_TX_PIN         17
#define UNO_UART_BAUD           9600

// ----------------------------------------------------------------------------
// Audio & Voice Activity Detection (VAD) Parameters
// ----------------------------------------------------------------------------
#define AUDIO_SAMPLE_RATE       16000
#define AUDIO_BITS_PER_SAMPLE   16
#define AUDIO_CHANNELS          1

// 320 samples @ 16kHz = 20ms per VAD frame (640 bytes of 16-bit PCM)
#define VAD_FRAME_SAMPLES       320
// Uplink WebSocket binary chunk size (bytes, excludes 16-byte protocol header)
#define WS_UPLINK_CHUNK_BYTES   1280
// Pre-roll ring buffer frames (10 * 20ms = 200ms preserved before speech trigger)
#define PREROLL_FRAMES          10

// Adaptive VAD thresholds (16-bit PCM average absolute amplitude)
#define VAD_NOISE_MARGIN        380   // Speech delta above calibrated noise floor
#define VAD_MIN_THRESHOLD       550   // Minimum absolute speech threshold
#define VAD_START_FRAMES        3     // Consecutive active frames (60ms) to trigger speech start
#define VAD_SILENCE_TIMEOUT_MS  1200  // Silence duration before ending utterance
#define MAX_RECORDING_MS        12000 // Hard cap per utterance (12 seconds)
#define ECHO_GUARD_DELAY_MS     350   // Delay after speaker finishes before mic resumes

// Heartbeat interval (milliseconds)
#define HEARTBEAT_INTERVAL_MS   15000

#endif // ESP32_BRAIN_CONFIG_H
