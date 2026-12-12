import { getWsBaseUrl } from './api';

export class DashboardWebSocketClient {
  constructor({ onEvent, onStatusChange }) {
    this.onEvent = onEvent;
    this.onStatusChange = onStatusChange;
    this.ws = null;
    this.shouldReconnect = false;
    this.reconnectTimer = null;
    this.pingTimer = null;
    this.attempt = 0;
  }

  connect(token) {
    if (!token) return;
    this.shouldReconnect = true;
    this.token = token;
    this._open();
  }

  _open() {
    if (!this.shouldReconnect || !this.token) return;
    const url = `${getWsBaseUrl()}/ws/dashboard?token=${encodeURIComponent(this.token)}`;
    try {
      this.ws = new WebSocket(url);
    } catch {
      this._scheduleReconnect();
      return;
    }

    this.ws.onopen = () => {
      this.attempt = 0;
      this.onStatusChange?.(true);
      this.pingTimer = setInterval(() => {
        if (this.ws?.readyState === WebSocket.OPEN) {
          this.ws.send(JSON.stringify({ type: 'ping' }));
        }
      }, 25000);
    };

    this.ws.onmessage = (evt) => {
      try {
        const parsed = JSON.parse(evt.data);
        if (parsed.event !== 'pong') {
          this.onEvent?.(parsed);
        }
      } catch {
        // ignore malformed frames
      }
    };

    this.ws.onclose = () => {
      this._cleanupTimers();
      this.onStatusChange?.(false);
      if (this.shouldReconnect) {
        this._scheduleReconnect();
      }
    };

    this.ws.onerror = () => {
      this.ws?.close();
    };
  }

  sendCommand(payload) {
    if (this.ws?.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify(payload));
      return true;
    }
    return false;
  }

  _cleanupTimers() {
    if (this.pingTimer) {
      clearInterval(this.pingTimer);
      this.pingTimer = null;
    }
    if (this.reconnectTimer) {
      clearTimeout(this.reconnectTimer);
      this.reconnectTimer = null;
    }
  }

  _scheduleReconnect() {
    const delay = Math.min(1000 * Math.pow(1.6, this.attempt), 15000);
    this.attempt += 1;
    this.reconnectTimer = setTimeout(() => this._open(), delay);
  }

  disconnect() {
    this.shouldReconnect = false;
    this._cleanupTimers();
    if (this.ws) {
      this.ws.close();
      this.ws = null;
    }
    this.onStatusChange?.(false);
  }
}
