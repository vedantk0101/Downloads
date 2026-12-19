/**
 * Continuous microphone voice recognition — INPUT ONLY.
 * Strictly NO text-to-speech, NO spoken output, NO automatic audio announcements.
 */

export function isVoiceSupported() {
  return typeof window !== 'undefined' && !!(window.SpeechRecognition || window.webkitSpeechRecognition);
}

export class VoiceInputController {
  constructor({ onTranscript, onInterim, onStateChange, onError }) {
    this.onTranscript = onTranscript;
    this.onInterim = onInterim;
    this.onStateChange = onStateChange;
    this.onError = onError;
    this.recognition = null;
    this.active = false;
    this.lastText = '';
    this.lastTime = 0;
    this.restartTimer = null;
  }

  start() {
    if (!isVoiceSupported()) {
      this.onError?.('Browser microphone speech recognition is not supported in this browser.');
      return false;
    }
    if (this.active) return true;
    const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
    const rec = new SpeechRec();
    rec.continuous = true;
    rec.interimResults = true;
    rec.lang = 'en-US';
    rec.maxAlternatives = 1;

    rec.onstart = () => {
      this.onStateChange?.(true);
    };

    rec.onresult = (event) => {
      let interim = '';
      for (let i = event.resultIndex; i < event.results.length; i++) {
        const res = event.results[i];
        const text = (res[0]?.transcript || '').trim();
        if (!text) continue;
        if (res.isFinal) {
          this.onInterim?.('');
          const normalized = text.toLowerCase();
          const now = Date.now();
          // Duplicate command suppression window (3.5s)
          if (normalized === this.lastText && now - this.lastTime < 3500) {
            continue;
          }
          this.lastText = normalized;
          this.lastTime = now;
          if (['stop listening', 'stop mic', 'stop microphone'].includes(normalized.replace(/[.!?]+$/, ''))) {
            this.stop();
            this.onTranscript?.(text, true);
            return;
          }
          this.onTranscript?.(text, false);
        } else {
          interim += text + ' ';
        }
      }
      if (interim) this.onInterim?.(interim.trim());
    };

    rec.onerror = (event) => {
      const err = event.error;
      if (err === 'no-speech' || err === 'aborted') return;
      if (err === 'not-allowed' || err === 'service-not-allowed') {
        this.active = false;
        this.onStateChange?.(false);
        this.onError?.('Microphone access denied.');
        return;
      }
      this.onError?.(`Voice recognition interrupted (${err}). Recovering...`);
    };

    rec.onend = () => {
      if (this.active) {
        clearTimeout(this.restartTimer);
        this.restartTimer = setTimeout(() => {
          if (this.active) {
            try {
              rec.start();
            } catch {
              // ignore restart race
            }
          }
        }, 250);
      } else {
        this.onStateChange?.(false);
      }
    };

    this.recognition = rec;
    this.active = true;
    try {
      rec.start();
      return true;
    } catch (e) {
      this.active = false;
      this.onStateChange?.(false);
      this.onError?.(String(e));
      return false;
    }
  }

  stop() {
    this.active = false;
    clearTimeout(this.restartTimer);
    if (this.recognition) {
      try {
        this.recognition.stop();
      } catch {
        // ignore stop race
      }
      this.recognition = null;
    }
    this.onInterim?.('');
    this.onStateChange?.(false);
  }

  toggle() {
    if (this.active) {
      this.stop();
      return false;
    }
    return this.start();
  }
}
