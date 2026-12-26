// Minimal procedural Web Audio synthesizer for tactical feedback (zero external audio files).

class SoundFX {
  constructor() {
    this.muted = localStorage.getItem("tt_muted") === "1";
    this.ctx = null;
  }

  _ensure() {
    if (this.muted) return null;
    if (!this.ctx) {
      const Ctx = window.AudioContext || window.webkitAudioContext;
      if (!Ctx) return null;
      this.ctx = new Ctx();
    }
    if (this.ctx.state === "suspended") {
      this.ctx.resume().catch(() => {});
    }
    return this.ctx;
  }

  toggleMute() {
    this.muted = !this.muted;
    localStorage.setItem("tt_muted", this.muted ? "1" : "0");
    return this.muted;
  }

  _tone(freq, dur, type = "triangle", gainVal = 0.08, delay = 0) {
    const ctx = this._ensure();
    if (!ctx) return;
    const t0 = ctx.currentTime + delay;
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.type = type;
    osc.frequency.setValueAtTime(freq, t0);
    gain.gain.setValueAtTime(0.0001, t0);
    gain.gain.exponentialRampToValueAtTime(gainVal, t0 + 0.01);
    gain.gain.exponentialRampToValueAtTime(0.0001, t0 + dur);
    osc.connect(gain);
    gain.connect(ctx.destination);
    osc.start(t0);
    osc.stop(t0 + dur + 0.02);
  }

  priorityPing() {
    this._tone(520, 0.11, "sine", 0.07, 0);
    this._tone(690, 0.14, "sine", 0.06, 0.07);
  }

  stepClick() {
    this._tone(310, 0.045, "triangle", 0.05);
  }

  diceRoll() {
    this._tone(240, 0.05, "square", 0.03, 0);
    this._tone(330, 0.05, "square", 0.03, 0.045);
    this._tone(420, 0.06, "triangle", 0.04, 0.09);
  }

  blockParry() {
    this._tone(880, 0.09, "triangle", 0.06, 0);
    this._tone(1170, 0.08, "sine", 0.04, 0.03);
  }

  hitInjury() {
    this._tone(130, 0.16, "sawtooth", 0.07, 0);
    this._tone(85, 0.18, "triangle", 0.08, 0.04);
  }

  oaAlert() {
    this._tone(620, 0.09, "sawtooth", 0.05, 0);
    this._tone(460, 0.12, "sawtooth", 0.05, 0.09);
  }

  victory() {
    this._tone(440, 0.14, "triangle", 0.07, 0);
    this._tone(554, 0.14, "triangle", 0.07, 0.11);
    this._tone(659, 0.28, "triangle", 0.08, 0.22);
  }

  tokenClink() {
    this._tone(680, 0.032, "triangle", 0.035, 0);
    this._tone(1040, 0.025, "sine", 0.02, 0.014);
  }

  clipClick() {
    this._tone(920, 0.022, "square", 0.022, 0);
  }

  spellCast() {
    this._tone(440, 0.10, "sine", 0.055, 0);
    this._tone(660, 0.12, "triangle", 0.05, 0.05);
    this._tone(880, 0.16, "sine", 0.045, 0.10);
  }
}

export const sfx = new SoundFX();
