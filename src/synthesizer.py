from array import array
import math
import os
import random
import wave
from typing import Dict, List, Tuple
from src.ast_nodes import (
    ProgramNode,
    PatternDefNode,
    TrackNode,
    RepeatNode,
    TransposeNode,
    TempoNode,
    PlayPatternNode,
    ChordNode,
    RestNode,
    NoteNode,
    TrackItem,
)
from src.semantic import pitch_to_midi

SAMPLE_RATE = 44100
TWO_PI = 2.0 * math.pi
TABLE_SIZE = 1024

DURATION_BEATS = {
    "whole": 4.0,
    "half": 2.0,
    "quarter": 1.0,
    "eighth": 0.5,
    "sixteenth": 0.25,
}

# Warmth low-pass filter cutoff frequencies (Hz) per waveform
WAVEFORM_LOWPASS_HZ = {
    "sine": None,
    "triangle": 3800.0,
    "square": 1500.0,
    "saw": 2000.0,
    "strings": 4200.0,  # Preserves silky bridge brilliance while keeping tone clean
    "noise": 3000.0,
}


def midi_to_freq(midi_number: int) -> float:
    """Convert MIDI note number to frequency in Hz (A4 = 440 Hz)."""
    return 440.0 * (2.0 ** ((midi_number - 69) / 12.0))


def _violin_body_gain(freq_hz: float) -> float:
    """Approximate acoustic body resonance curve of a bowed wooden string instrument."""
    base = 0.52
    wood_air = 0.68 * math.exp(-((freq_hz - 320.0) / 180.0) ** 2)
    mid_body = 0.45 * math.exp(-((freq_hz - 980.0) / 420.0) ** 2)
    bridge_hill = 0.50 * math.exp(-((freq_hz - 2400.0) / 700.0) ** 2)
    rolloff = 1.0 / (1.0 + (freq_hz / 3800.0) ** 3)
    return (base + wood_air + mid_body + bridge_hill) * rolloff


def build_strings_wavetable(freq_hz: float) -> List[float]:
    """
    Build a band-limited, body-shaped Helmholtz wavetable for clean bowed strings.
    Contains TABLE_SIZE + 1 samples (last wraps to first) for branchless interpolation.
    """
    max_harmonics = min(24, max(1, int(11000.0 / max(freq_hz, 20.0))))
    harmonics: List[Tuple[int, float]] = []
    for k in range(1, max_harmonics + 1):
        h_freq = freq_hz * k
        # Alternating sign produces a smooth Helmholtz bowed-string ramp shape
        sign = 1.0 if (k % 2 == 1) else -1.0
        amp = sign * (1.0 / (k ** 1.15)) * _violin_body_gain(h_freq)
        harmonics.append((k, amp))

    table = [0.0] * (TABLE_SIZE + 1)
    peak = 0.0
    for i in range(TABLE_SIZE):
        phase = i / TABLE_SIZE
        val = 0.0
        for k, amp in harmonics:
            val += amp * math.sin(TWO_PI * k * phase)
        table[i] = val
        if abs(val) > peak:
            peak = abs(val)

    if peak > 0.0:
        inv_peak = 1.0 / peak
        for i in range(TABLE_SIZE):
            table[i] *= inv_peak

    table[TABLE_SIZE] = table[0]
    return table


def sample_waveform(waveform: str, phase: float, rng: random.Random) -> float:
    """Evaluate basic waveform amplitude in [-1.0, 1.0] for a given phase in [0, 1)."""
    if waveform == "sine":
        return 0.92 * math.sin(TWO_PI * phase) + 0.08 * math.sin(2.0 * TWO_PI * phase)
    if waveform == "square":
        return 1.0 if phase < 0.5 else -1.0
    if waveform == "saw":
        return 2.0 * phase - 1.0
    if waveform == "triangle":
        return 4.0 * phase if phase < 0.25 else (2.0 - 4.0 * phase if phase < 0.75 else 4.0 * phase - 4.0)
    if waveform == "noise":
        return rng.uniform(-1.0, 1.0)
    return 0.0


def smoothstep(x: float) -> float:
    """Smooth cosine S-curve transition in [0, 1] for click-free envelopes."""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    return 0.5 - 0.5 * math.cos(math.pi * x)


def envelope_gain(envelope: str, waveform: str, t: float, duration_sec: float) -> float:
    """Compute smooth ADSR-like amplitude multiplier in [0.0, 1.0] at time t."""
    if duration_sec <= 0.0:
        return 0.0

    # Bowed string articulation profiles
    if waveform == "strings":
        if envelope == "pluck":  # Crisp pizzicato / spiccato
            attack = min(0.012, duration_sec * 0.12)
            release = min(0.04, duration_sec * 0.25)
            if t < attack:
                return smoothstep(t / attack)
            decay = math.exp(-3.4 * ((t - attack) / max(duration_sec - attack, 1e-6)))
            if t > duration_sec - release:
                return decay * smoothstep((duration_sec - t) / release)
            return decay
        if envelope == "pad":    # Lush legato ensemble swell
            attack = min(0.14, duration_sec * 0.32)
            release = min(0.16, duration_sec * 0.30)
            if t < attack:
                return smoothstep(t / attack)
            if t > duration_sec - release:
                return smoothstep((duration_sec - t) / release)
            return 1.0
        # Default "organ" on strings -> expressive bowed detache
        attack = min(0.045, duration_sec * 0.22)
        release = min(0.065, duration_sec * 0.25)
        if t < attack:
            return smoothstep(t / attack)
        sustain = 0.88 + 0.12 * math.exp(-4.0 * (t - attack))
        if t > duration_sec - release:
            return sustain * smoothstep((duration_sec - t) / release)
        return sustain

    if envelope == "pluck":
        attack = min(0.008, duration_sec * 0.1)
        release = min(0.035, duration_sec * 0.25)
        if t < attack:
            return smoothstep(t / attack)
        decay = math.exp(-3.8 * ((t - attack) / max(duration_sec - attack, 1e-6)))
        if t > duration_sec - release:
            return decay * smoothstep((duration_sec - t) / release)
        return decay

    if envelope == "pad":
        attack = min(0.18, duration_sec * 0.35)
        release = min(0.22, duration_sec * 0.35)
        if t < attack:
            return smoothstep(t / attack)
        if t > duration_sec - release:
            return smoothstep((duration_sec - t) / release)
        return 1.0

    # Default: "organ"
    attack = min(0.015, duration_sec * 0.15)
    release = min(0.04, duration_sec * 0.25)
    if t < attack:
        return smoothstep(t / attack)
    sustain = 0.85 + 0.15 * math.exp(-6.0 * (t - attack))
    if t > duration_sec - release:
        return sustain * smoothstep((duration_sec - t) / release)
    return sustain


def apply_lowpass(samples: List[float], cutoff_hz: float) -> List[float]:
    """Apply a warm 1-pole IIR low-pass filter to tame harsh high harmonics."""
    if not samples:
        return samples
    rc = 1.0 / (TWO_PI * cutoff_hz)
    dt = 1.0 / SAMPLE_RATE
    alpha = dt / (rc + dt)

    filtered = [0.0] * len(samples)
    y = 0.0
    for i, x in enumerate(samples):
        y += alpha * (x - y)
        filtered[i] = y
    return filtered


def _apply_allpass(samples: List[float], delay: int, gain: float) -> List[float]:
    """Schroeder all-pass diffuser to turn discrete echoes into smooth hall reverb."""
    n = len(samples)
    out = [0.0] * n
    state = [0.0] * n
    for i in range(n):
        delayed = state[i - delay] if i >= delay else 0.0
        w = samples[i] + gain * delayed
        state[i] = w
        out[i] = -gain * w + delayed
    return out


def apply_room_reverb(samples: List[float], wet: float = 0.24) -> List[float]:
    """Apply a smooth concert-hall Schroeder reverb (4 comb filters + 2 all-pass diffusers)."""
    if not samples:
        return samples

    tail_samples = int(0.6 * SAMPLE_RATE)
    padded = samples + [0.0] * tail_samples
    n = len(padded)

    taps = [
        (int(0.0297 * SAMPLE_RATE), 0.36),
        (int(0.0371 * SAMPLE_RATE), 0.33),
        (int(0.0411 * SAMPLE_RATE), 0.30),
        (int(0.0437 * SAMPLE_RATE), 0.27),
    ]

    wet_buf = [0.0] * n
    for delay, decay in taps:
        comb = [0.0] * n
        for i in range(n):
            val = padded[i]
            if i >= delay:
                val += comb[i - delay] * decay
            comb[i] = val
            wet_buf[i] += val

    # Smooth metallic resonances with two cascaded all-pass diffusers + warmth filter
    wet_buf = _apply_allpass(wet_buf, int(0.0051 * SAMPLE_RATE), 0.5)
    wet_buf = _apply_allpass(wet_buf, int(0.0017 * SAMPLE_RATE), 0.5)
    wet_buf = apply_lowpass(wet_buf, 2800.0)

    tap_scale = wet / len(taps)
    dry = 1.0 - wet * 0.45
    return [padded[i] * dry + wet_buf[i] * tap_scale for i in range(n)]


class Synthesizer:
    """Walks the validated AST and renders warm, multi-track 16-bit PCM WAV audio."""

    def __init__(self, program: ProgramNode):
        self.program = program
        self.patterns: Dict[str, PatternDefNode] = {p.name: p for p in program.patterns}
        self.rng = random.Random(42)
        self._strings_cache: Dict[int, List[float]] = {}

    def _get_strings_table(self, midi_note: int) -> List[float]:
        table = self._strings_cache.get(midi_note)
        if table is None:
            table = build_strings_wavetable(midi_to_freq(midi_note))
            self._strings_cache[midi_note] = table
        return table

    def render(self, output_path: str | None = None) -> str:
        target_path = output_path or self.program.output_file
        track_buffers = [self._render_track(track) for track in self.program.tracks]
        mixed = self._mix_tracks(track_buffers)
        self._write_wav(mixed, target_path)
        return target_path

    def _render_track(self, track: TrackNode) -> List[float]:
        samples: List[float] = []
        state = {"bpm": self.program.tempo}
        self._render_items(track.body, track.waveform, track.envelope, 0, state, samples)

        cutoff = WAVEFORM_LOWPASS_HZ.get(track.waveform)
        if cutoff is not None:
            samples = apply_lowpass(samples, cutoff)
        return samples

    def _render_items(
        self,
        items: List[TrackItem],
        waveform: str,
        envelope: str,
        transpose_offset: int,
        state: Dict[str, int],
        out: List[float],
    ) -> None:
        for item in items:
            if isinstance(item, TempoNode):
                state["bpm"] = item.bpm
            elif isinstance(item, NoteNode):
                vol = (item.volume if item.volume is not None else 100) / 100.0
                out.extend(
                    self._generate_tone(
                        [item.pitch], item.duration, item.dotted, waveform, envelope, vol, transpose_offset, state["bpm"]
                    )
                )
            elif isinstance(item, ChordNode):
                vol = (item.volume if item.volume is not None else 100) / 100.0
                out.extend(
                    self._generate_tone(
                        item.pitches, item.duration, item.dotted, waveform, envelope, vol, transpose_offset, state["bpm"]
                    )
                )
            elif isinstance(item, RestNode):
                beats = DURATION_BEATS[item.duration] * (1.5 if item.dotted else 1.0)
                num_samples = int(beats * (60.0 / state["bpm"]) * SAMPLE_RATE)
                out.extend([0.0] * num_samples)
            elif isinstance(item, RepeatNode):
                for _ in range(item.count):
                    self._render_items(item.body, waveform, envelope, transpose_offset, state, out)
            elif isinstance(item, TransposeNode):
                self._render_items(
                    item.body, waveform, envelope, transpose_offset + item.semitones, state, out
                )
            elif isinstance(item, PlayPatternNode):
                pattern = self.patterns[item.pattern_name]
                self._render_items(pattern.body, waveform, envelope, transpose_offset, state, out)

    def _generate_strings_tone(
        self,
        midi_notes: List[int],
        duration_sec: float,
        num_samples: int,
        envelope: str,
        volume: float,
    ) -> List[float]:
        """Render a clean 3-voice detuned string ensemble using cached band-limited wavetables."""
        inv_sr = 1.0 / SAMPLE_RATE
        t_size = TABLE_SIZE
        detune_ratios = (0.9968, 1.0, 1.0032)  # ~ +/-5.5 cents orchestral chorus
        init_phases = (0.0, 0.37, 0.71)

        # Build flat voice list: (table, base_step, current_phase)
        tables: List[List[float]] = []
        steps: List[float] = []
        phases: List[float] = []
        for midi_n in midi_notes:
            tbl = self._get_strings_table(midi_n)
            freq = midi_to_freq(midi_n)
            for detune, p0 in zip(detune_ratios, init_phases):
                tables.append(tbl)
                steps.append(freq * detune * inv_sr)
                phases.append(p0)

        num_voices = len(tables)
        scale = volume / max(len(midi_notes) * 2.1, 1.0)  # Balanced ensemble loudness

        use_vibrato = envelope != "pluck" and duration_sec >= 0.32
        vib_rate = 5.4
        vib_depth = 0.0032 if envelope == "pad" else 0.0022
        sin_fn = math.sin

        buf = [0.0] * num_samples
        for i in range(num_samples):
            t = i * inv_sr
            if use_vibrato:
                vib_ramp = t / 0.22 if t < 0.22 else 1.0
                vib_mult = 1.0 + vib_depth * vib_ramp * sin_fn(TWO_PI * vib_rate * t)
            else:
                vib_mult = 1.0

            sample_sum = 0.0
            for v in range(num_voices):
                p = phases[v]
                idx_f = p * t_size
                idx = int(idx_f)
                tbl = tables[v]
                sample_sum += tbl[idx] + (idx_f - idx) * (tbl[idx + 1] - tbl[idx])

                p += steps[v] * vib_mult
                if p >= 1.0:
                    p -= int(p)
                phases[v] = p

            buf[i] = sample_sum * scale * envelope_gain(envelope, "strings", t, duration_sec)
        return buf

    def _generate_tone(
        self,
        pitches: List[str],
        duration_name: str,
        dotted: bool,
        waveform: str,
        envelope: str,
        volume: float,
        transpose_offset: int,
        bpm: int,
    ) -> List[float]:
        beats = DURATION_BEATS[duration_name] * (1.5 if dotted else 1.0)
        duration_sec = beats * (60.0 / bpm)
        num_samples = int(duration_sec * SAMPLE_RATE)
        midi_notes = [pitch_to_midi(p) + transpose_offset for p in pitches]

        if waveform == "strings":
            return self._generate_strings_tone(midi_notes, duration_sec, num_samples, envelope, volume)

        freqs = [midi_to_freq(m) for m in midi_notes]
        phases = [0.0] * len(freqs)
        scale = volume / max(len(freqs), 1)
        inv_sr = 1.0 / SAMPLE_RATE

        use_vibrato = waveform != "noise" and (envelope == "pad" or duration_sec >= 0.4)
        vib_rate = 5.0
        vib_depth = 0.0025 if envelope == "pad" else 0.0015

        buf = [0.0] * num_samples
        rng = self.rng
        for i in range(num_samples):
            t = i * inv_sr
            if use_vibrato:
                vib_ramp = min(1.0, t / 0.25)
                vib_mult = 1.0 + vib_depth * vib_ramp * math.sin(TWO_PI * vib_rate * t)
            else:
                vib_mult = 1.0

            raw = 0.0
            for j, f in enumerate(freqs):
                raw += sample_waveform(waveform, phases[j], rng)
                phases[j] = (phases[j] + f * vib_mult * inv_sr) % 1.0

            buf[i] = raw * scale * envelope_gain(envelope, waveform, t, duration_sec)
        return buf

    def _mix_tracks(self, buffers: List[List[float]]) -> List[float]:
        if not buffers:
            return []
        max_len = max(len(b) for b in buffers)
        mixed = [0.0] * max_len
        for buf in buffers:
            for i, sample in enumerate(buf):
                mixed[i] += sample

        mixed = apply_room_reverb(mixed, wet=0.24)

        peak = max((abs(s) for s in mixed), default=0.0)
        if peak > 0.95:
            gain = 0.92 / peak
            mixed = [math.tanh(s * gain * 1.1) / math.tanh(1.1) * 0.95 for s in mixed]
        return mixed

    def _write_wav(self, samples: List[float], filepath: str) -> None:
        parent = os.path.dirname(filepath)
        if parent:
            os.makedirs(parent, exist_ok=True)

        pcm = array("h", (int(max(-1.0, min(1.0, s)) * 32767) for s in samples))
        with wave.open(filepath, "w") as wav_file:
            wav_file.setnchannels(1)
            wav_file.setsampwidth(2)
            wav_file.setframerate(SAMPLE_RATE)
            wav_file.writeframes(pcm.tobytes())