/* All sounds are made here, from noise and simple waves: nothing to download.
   Each set of pieces has its own voice. */

const VOICES = {
  wood: { step: [["knock", 760, 0.5]], thud: [["knock", 190, 1.4], ["thump", 90, 0.5]], hit: [["knock", 420, 1], ["knock", 980, 0.6, 0.03]], broken: [["knock", 620, 0.8], ["knock", 1300, 0.5, 0.05], ["knock", 880, 0.4, 0.11], ["knock", 1500, 0.3, 0.18]] },
  food: { step: [["ring", 1650, 0.16], ["knock", 1400, 0.2]], thud: [["ring", 720, 0.25], ["thump", 110, 0.6]], hit: [["ring", 2300, 0.25], ["knock", 700, 0.7]], broken: [["squish", 500, 0.7], ["ring", 2900, 0.2, 0.04], ["ring", 3500, 0.13, 0.1], ["ring", 2500, 0.1, 0.17]] },
  jelly: { step: [["bloop", 340, 0.35]], thud: [["bloop", 150, 0.7], ["squish", 260, 0.3]], hit: [["bloop", 520, 0.5], ["squish", 500, 0.5]], broken: [["bloop", 760, 0.5], ["squish", 900, 0.5], ["bloop", 1050, 0.25, 0.07], ["bloop", 1350, 0.18, 0.13]] },
  cubes: { step: [["beep", 440, 0.12]], thud: [["beep", 110, 0.22], ["crush", 300, 0.3]], hit: [["beep", 220, 0.2], ["crush", 900, 0.5]], broken: [["crush", 1300, 0.7], ["fall", 700, 0.16]] },
  cards: { step: [["knock", 1500, 0.4], ["squish", 2400, 0.2]], thud: [["knock", 230, 1.3], ["thump", 95, 0.5]], hit: [["knock", 2100, 0.9], ["knock", 520, 0.8, 0.02]], broken: [0, 0.03, 0.06, 0.09, 0.12, 0.16, 0.2, 0.25].map((after, i) => ["knock", 2600 - i * 130, 0.45, after]) },
};
const TUNES = {
  promote: { notes: [523, 659, 784, 1047, 1319, 1568], gap: 0.085, late: 0.05 },
  win: { notes: [523, 523, 523, 698, 880, 784, 1047], gap: 0.13, late: 0 },
  draw: { notes: [440, 392, 440, 392], gap: 0.2, late: 0 },
};

export class Sounds {
  constructor(enabled) {
    this.enabled = enabled;
    this.kind = "wood";
    this.audio = null;
  }

  /* Browsers allow sound only after a touch. */
  unlock() {
    this.audio ??= new (window.AudioContext || window.webkitAudioContext)();
    this.audio.resume();
  }

  play(name, { pitch = 1, loudness = 1, delay = 0, seconds = 0.4 } = {}) {
    if (!this.enabled() || this.audio?.state !== "running") return;
    const { audio } = this;
    this.now = audio.currentTime + delay;
    const varied = pitch * (0.95 + Math.random() * 0.1);
    const voice = VOICES[this.kind];
    if (TUNES[name]) {
      const { notes, gap, late } = TUNES[name];
      notes.forEach((note, i) => this.note(note, 0.22, late + i * gap, i === notes.length - 1 ? 0.7 : 0.24));
      return;
    }
    const recipe = {
      break: voice.broken,
      coppe: [["ring", 880, 0.3], ["ring", 1100, 0.2, 0.09], ["bloop", 300, 0.3, 0.16]],
      spade: [["ring", 2700, 0.26], ["ring", 3400, 0.2, 0.05], ["ring", 2300, 0.16, 0.13]],
      denari: [0, 0.06, 0.11, 0.17, 0.25, 0.36].map((after, i) => ["ring", [3100, 3700, 3300, 4100, 3500, 3900][i], 0.18, after]),
      bastoni: [["knock", 260, 1.3], ["knock", 340, 0.9, 0.1], ["knock", 220, 0.7, 0.2]],
      quack: [["reed", 420, 0.5], ["reed", 380, 0.35, 0.11]],
      boom: [["crush", 260, 3], ["thump", 60, 2.2], ["crush", 900, 1.6, 0.04], ["thump", 42, 2, 0.12], ["crush", 140, 2, 0.22]],
      fuse: [["squish", 2600, 0.5], ["squish", 3000, 0.5, 0.16], ["squish", 3400, 0.5, 0.32]],
      knock: [["knock", 760, 0.5]],
      warn: [["knock", 1100, 0.5], ["knock", 1100, 0.5, 0.15], ["knock", 1100, 0.5, 0.3]],
      pick: [[...voice.step[0]].map((value, i) => (i === 1 ? value * 1.5 : i === 2 ? value * 0.5 : value))],
      bonk: [...voice.hit, ["bloop", 260, 0.4]],
      check: [["note", 880, 0.2], ["note", 698, 0.22, 0.13]],
      call: [["note", 523, 0.18], ["note", 784, 0.22, 0.1]],
      doom: [["note", 392, 0.2], ["note", 370, 0.2, 0.24], ["note", 349, 0.2, 0.48], ["note", 330, 0.25, 0.72]],
      melt: [["bloop", 420, 0.35], ["bloop", 300, 0.35, 0.25], ["bloop", 210, 0.35, 0.5], ["bloop", 140, 0.4, 0.75]],
    }[name] ?? voice[name];
    if (recipe) for (const [how, tone, volume, after = 0] of recipe) this[how](tone * varied, volume * loudness, after);
    if (name === "glide") this.sweep(500, 1500, 0.1, seconds);
    if (name === "chute") this.sweep(900, 260, 0.3, 0.8);
    if (name === "slide") this.sweep(180, 420, 0.4, seconds);
    if (name === "slash") this.sweep(1200, 6500, 0.4, 0.17);
    if (name === "rear") this.sweep(500, 1900, 0.14, 0.34);
    if (name === "waltz") [0, 1, 2, 4].forEach((step, i) => this.note(1047 * 2 ** (step / 6), 0.05, i * seconds * 0.22, 0.3));
    if (name === "whirl") {
      this.sweep(400, 3600, 0.28, 0.55);
      [0, 2, 4, 6, 8, 10].forEach((step, i) => this.note(784 * 2 ** (step / 12), 0.07, i * 0.08, 0.2));
    }
  }

  /* --- Instruments ------------------------------------------------------------------- */

  out(volume, start, length, ...chain) {
    const gain = new GainNode(this.audio, { gain: 0 });
    gain.gain.setValueAtTime(0.0001, start);
    gain.gain.exponentialRampToValueAtTime(Math.max(0.0002, volume), start + 0.006);
    gain.gain.exponentialRampToValueAtTime(0.0001, start + length);
    chain.reduce((from, to) => from.connect(to)).connect(gain).connect(this.audio.destination);
  }

  wave(type, from, to, volume, after, length) {
    const start = this.now + after;
    const source = new OscillatorNode(this.audio, { type, frequency: from });
    if (to !== from) source.frequency.exponentialRampToValueAtTime(to, start + length);
    this.out(volume, start, length, source);
    source.start(start);
    source.stop(start + length);
  }

  hiss(filter, volume, after, length, sweepTo) {
    if (!this.noise) {
      this.noise = this.audio.createBuffer(1, this.audio.sampleRate, this.audio.sampleRate);
      const samples = this.noise.getChannelData(0);
      for (let i = 0; i < samples.length; i += 1) samples[i] = Math.random() * 2 - 1;
    }
    const start = this.now + after;
    const source = new AudioBufferSourceNode(this.audio, { buffer: this.noise, loop: true });
    const shaped = new BiquadFilterNode(this.audio, filter);
    if (sweepTo) shaped.frequency.exponentialRampToValueAtTime(sweepTo, start + length);
    this.out(volume, start, length, source, shaped);
    source.start(start, Math.random() * 0.5);
    source.stop(start + length);
  }

  knock(tone, volume, after) { this.hiss({ type: "bandpass", frequency: tone, Q: 4 }, volume * 1.6, after, 0.07); }
  squish(tone, volume, after) { this.hiss({ type: "bandpass", frequency: tone * 2, Q: 1.5 }, volume * 0.5, after, 0.2, tone * 0.5); }
  crush(tone, volume, after) { this.hiss({ type: "lowpass", frequency: tone * 3, Q: 1 }, volume * 0.35, after, 0.28, tone * 0.4); }
  sweep(from, to, volume, length) { this.hiss({ type: "bandpass", frequency: from, Q: 1.6 }, volume * 0.6, 0, length, to); }
  thump(tone, volume, after) { this.wave("sine", tone * 1.6, tone * 0.6, volume * 0.7, after, 0.16); }
  /* Something between a clarinet and a bath toy. */
  reed(tone, volume, after) {
    for (const [part, share] of [[1, 0.3], [3, 0.24], [5, 0.14], [7, 0.06]]) this.wave("sawtooth", tone * part * 1.1, tone * part * 0.82, volume * share * 0.5, after, 0.13);
  }
  bloop(tone, volume, after) { this.wave("sine", tone, tone * 1.9, volume * 0.4, after, 0.12); }
  beep(tone, volume, after) { this.wave("square", tone, tone, volume * 0.35, after, 0.07); }
  fall(tone, volume, after) { this.wave("square", tone, tone * 0.15, volume * 0.35, after, 0.35); }
  ring(tone, volume, after) {
    [1, 2.76, 5.4].forEach((part, i) => this.wave("sine", tone * part, tone * part, (volume * 0.6) / (i + 1) ** 1.5, after, 0.34 / (i + 1)));
  }
  note(tone, volume, after = 0, length = 0.3) {
    const type = { wood: "triangle", food: "triangle", jelly: "sine", cubes: "square", cards: "triangle" }[this.kind];
    this.wave(type, tone, tone, volume * (type === "square" ? 0.3 : 0.7), after, length);
    if (this.kind === "food") this.wave("sine", tone * 3, tone * 3, volume * 0.15, after, length * 0.6);
  }
}
