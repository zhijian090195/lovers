/* An original lyrical piano piece for the gallery, played live with Web Audio.
 * Piano: Salamander Grand Piano samples (CC-BY 3.0, Alexander Holm), self-hosted in assets/piano/.
 * API: GalleryMusic.start(), .toggle(), .setMood(0..1)  (1 = standing at a photo), .setEnd(bool), .on
 */
(function () {
  const KEY = 1;                 // transpose: written in C, sounds in D-flat major
  const BPM = 66, BEAT = 60 / BPM, BAR = BEAT * 4;
  const SAMPLES = ["A1", "C2", "Ds2", "Fs2", "A2", "C3", "Ds3", "Fs3", "A3", "C4", "Ds4", "Fs4", "A4", "C5", "Ds5", "Fs5", "A5", "C6", "Ds6", "Fs6", "A6", "C7"];
  const PC = { C: 0, Ds: 3, Fs: 6, A: 9 };
  const midiOf = n => { const m = n.match(/^([A-Z]s?)(\d)$/); return 12 * (+m[2] + 1) + PC[m[1]]; };
  const N = s => { const m = s.match(/^([A-G])(b|#)?(\d)$/); return 12 * (+m[3] + 1) + { C: 0, D: 2, E: 4, F: 5, G: 7, A: 9, B: 11 }[m[1]] + (m[2] === "#" ? 1 : m[2] === "b" ? -1 : 0); };

  // left hand: four chord tones per bar, broken into eighth notes; two chords in a bar are written as [a, b]
  const H = (...n) => n.map(N);
  const CHORDS = [
    H("C2", "G2", "E3", "B3"), H("B1", "G2", "D3", "G3"), H("A1", "E2", "C3", "B3"), H("E2", "B2", "D3", "G3"),
    H("F2", "C3", "E3", "A3"), H("E2", "C3", "G3", "C4"), H("D2", "A2", "F3", "E4"), [H("G2", "D3", "C4", "F4"), H("G2", "D3", "B3", "F4")],
    H("C2", "G2", "E3", "B3"), H("B1", "G2", "D3", "G3"), H("A1", "E2", "C3", "B3"), H("G1", "D2", "B2", "E3"),
    H("F2", "C3", "E3", "A3"), H("G2", "D3", "B3", "E4"), [H("A1", "E2", "C3", "G3"), H("D2", "A2", "F3", "C4")], [H("G2", "D3", "C4", "F4"), H("G2", "D3", "B3", "F4")],
  ];
  // right hand: [note, beats] per bar
  const M = [
    [["E5", 2], ["D5", 1], ["E5", 1]], [["D5", 3], ["G4", 1]], [["C5", 2], ["B4", 1], ["C5", 1]], [["B4", 3], ["G4", 1]],
    [["A4", 1.5], ["C5", 0.5], ["F5", 2]], [["E5", 2], ["D5", 1], ["C5", 1]], [["D5", 1.5], ["E5", 0.5], ["F5", 1], ["A5", 1]], [["G5", 4]],
    [["G5", 1.5], ["E5", 0.5], ["C6", 2]], [["B5", 2], ["G5", 1], ["D5", 1]], [["E5", 1], ["A5", 2], ["G5", 0.5], ["A5", 0.5]], [["B5", 3], ["G5", 1]],
    [["A5", 1.5], ["G5", 0.5], ["F5", 1], ["E5", 1]], [["D5", 1.5], ["E5", 0.5], ["F5", 1], ["G5", 1]], [["E5", 1.5], ["D5", 0.5], ["C5", 1], ["A4", 1]], [["D5", 2], ["B4", 2]],
  ];
  const ARP = [0, 1, 2, 3, 2, 1, 2, 3];

  let ctx, master, tone, dry, wet, buffers = {}, ready = false, on = false, started = false;
  let nextBar = 0, barIdx = 0, loop = 0, timer = null, mood = 0, end = false;

  function impulse(sec) {
    const len = ctx.sampleRate * sec, b = ctx.createBuffer(2, len, ctx.sampleRate);
    for (let c = 0; c < 2; c++) { const d = b.getChannelData(c); for (let i = 0; i < len; i++) d[i] = (Math.random() * 2 - 1) * Math.pow(1 - i / len, 3.2); }
    return b;
  }
  async function init() {
    ctx = new (window.AudioContext || window.webkitAudioContext)();
    master = ctx.createGain(); master.gain.value = 0;
    tone = ctx.createBiquadFilter(); tone.type = "lowpass"; tone.frequency.value = 5200; tone.Q.value = 0.3;
    dry = ctx.createGain(); dry.gain.value = 0.8;
    const verb = ctx.createConvolver(); verb.buffer = impulse(3.4);
    wet = ctx.createGain(); wet.gain.value = 0.42;
    tone.connect(dry).connect(master); tone.connect(verb).connect(wet).connect(master); master.connect(ctx.destination);
    await Promise.all(SAMPLES.map(async n => {
      const r = await fetch(`assets/piano/${n}.mp3`); buffers[midiOf(n)] = await ctx.decodeAudioData(await r.arrayBuffer());
    }));
    ready = true;
  }
  const sampleKeys = () => Object.keys(buffers).map(Number);
  function note(midi, t, dur, vel) {
    midi += KEY;
    const keys = sampleKeys(); let best = keys[0];
    keys.forEach(k => { if (Math.abs(k - midi) < Math.abs(best - midi)) best = k; });
    const src = ctx.createBufferSource(); src.buffer = buffers[best]; src.playbackRate.value = Math.pow(2, (midi - best) / 12);
    const g = ctx.createGain(), v = vel * (0.9 + Math.random() * 0.2);
    g.gain.setValueAtTime(v, t); g.gain.setValueAtTime(v, t + dur); g.gain.exponentialRampToValueAtTime(0.0005, t + dur + 1.6);
    src.connect(g).connect(tone); src.start(t + (Math.random() - 0.5) * 0.012); src.stop(t + dur + 1.7);
  }
  function pad(chord, t, dur) {
    const g = ctx.createGain(); g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(0.022, t + dur * 0.4); g.gain.linearRampToValueAtTime(0, t + dur + 0.6);
    const f = ctx.createBiquadFilter(); f.type = "lowpass"; f.frequency.value = 700; f.connect(g).connect(tone);
    [chord[0] + 12, chord[1] + 12, chord[2] + 12].forEach((m, i) => [-4, 4].forEach(det => {
      const o = ctx.createOscillator(); o.type = "triangle"; o.frequency.value = 440 * Math.pow(2, (m + KEY - 69) / 12); o.detune.value = det + i;
      o.connect(f); o.start(t); o.stop(t + dur + 0.7);
    }));
  }
  function scheduleBar(i, t) {
    const c = CHORDS[i], halves = Array.isArray(c[0]) ? c : [c, c];
    ARP.forEach((k, j) => { const ch = halves[j < 4 ? 0 : 1]; note(ch[k], t + j * BEAT / 2, j % 4 === 0 ? BEAT * 2 : BEAT * 1.4, j === 0 ? 0.34 : 0.2); });
    pad(halves[0], t, BAR / 2); pad(halves[1], t + BAR / 2, BAR / 2);
    let b = 0;
    M[i].forEach(([n, beats]) => {
      const m = N(n), vel = 0.42 + (beats >= 2 ? 0.06 : 0);
      note(m, t + b * BEAT, beats * BEAT, vel);
      if (loop % 2 === 1) note(m - 12, t + b * BEAT, beats * BEAT, vel * 0.35);   // second time round: warmer, doubled an octave below
      b += beats;
    });
  }
  function tick() {
    while (nextBar < ctx.currentTime + 0.8) {
      scheduleBar(barIdx, nextBar); nextBar += BAR;
      barIdx = (barIdx + 1) % CHORDS.length; if (barIdx === 0) loop++;
    }
  }
  function level() { return on ? (end ? 0.32 : 0.5 + 0.12 * mood) : 0; }
  function apply(slow) {
    if (!ctx) return; const t = ctx.currentTime;
    master.gain.cancelScheduledValues(t); master.gain.setValueAtTime(master.gain.value, t); master.gain.linearRampToValueAtTime(level(), t + (slow ? 3 : 1.2));
    tone.frequency.cancelScheduledValues(t); tone.frequency.setValueAtTime(tone.frequency.value, t); tone.frequency.linearRampToValueAtTime(4200 + 7000 * mood, t + 1.2);
  }
  window.GalleryMusic = {
    get on() { return on; },
    async start() {
      if (started) return; started = true; on = true;
      try { await init(); } catch (e) { console.warn("music unavailable", e); on = false; return; }
      if (ctx.state === "suspended") await ctx.resume();
      nextBar = ctx.currentTime + 0.15; tick(); timer = setInterval(tick, 120); apply(true);
    },
    toggle() {
      if (!started) { this.start(); return true; }
      on = !on; if (on && ctx.state === "suspended") ctx.resume(); apply(false); return on;
    },
    setMood(m) { if (Math.abs(m - mood) < 0.05) return; mood = m; if (ready && on) apply(false); },
    setEnd(e) { end = e; if (ready && on) apply(true); },
  };
})();
