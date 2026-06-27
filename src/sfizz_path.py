"""Render through sfizz + the Sonatina (SSO) CC0 string library.

This is the "tier 2" string realism: real recorded samples played by the locally
built `sfizz_render`, driven by a CC1 automation curve. In SSO's solo-string SFZ,
**CC1 = Dynamics** and is wired to BOTH gain and filter cutoff, so raising CC1
makes the note louder AND brighter — i.e. real bow-pressure timbre change, not
just volume. We synthesise a musical CC1 curve per note (soft attack -> body ->
gentle arch on long notes -> release) from note velocity.

Pipeline: note events -> MIDI (notes + CC1) -> sfizz_render -> WAV -> ffmpeg MP3.
"""
from __future__ import annotations

import os
import subprocess

import mido

from config import FFMPEG, SSO_DIR, SFIZZ_BIN
import instruments

# Instrument -> SSO SFZ path now comes from the single registry (instruments.py).
SFZ = instruments.sfizz_instruments()
PPQ = 480

# --- articulation (keyswitch) support --------------------------------------
# SSO solo-string "KS" patches hold every articulation and switch by keyswitch
# notes (c2..a2). Per note we pick legato (connected lines), staccato (short),
# marcato (accent) or sustain, so flowing melodies stop re-attacking every note.
_NOTE_PC = {"c": 0, "c#": 1, "d": 2, "d#": 3, "e": 4, "f": 5,
            "f#": 6, "g": 7, "g#": 8, "a": 9, "a#": 10, "b": 11}


def _note_to_midi(s):
    import re
    m = re.match(r"([a-g]#?)(-?\d+)", s.strip().lower())
    return (int(m.group(2)) + 1) * 12 + _NOTE_PC[m.group(1)]   # c4 = 60


def ks_path_for(sfz_rel):
    """Derive the keyswitch SFZ from a 'Sustain' SFZ; None if unavailable."""
    if sfz_rel and sfz_rel.endswith("Sustain.sfz"):
        cand = sfz_rel[:-len("Sustain.sfz")] + "KS.sfz"
        if os.path.exists(os.path.join(SSO_DIR, cand)):
            return cand
    return None


def parse_keyswitches(ks_abspath):
    """{lowercased articulation label -> keyswitch MIDI note}."""
    import re
    ks, last = {}, None
    for line in open(ks_abspath, errors="ignore"):
        m = re.search(r"sw_last=(\S+)", line)
        if m:
            last = m.group(1)
        m = re.search(r"sw_label=(.+)", line)
        if m and last is not None:
            ks[m.group(1).strip().lower()] = _note_to_midi(last)
    return ks


def _ks_note(ks_map, *keywords):
    for kw in keywords:
        for label, note in ks_map.items():
            if kw in label:
                return note
    return None


def _choose_articulation(dur, gap_to_next):
    if dur < 0.22:
        return ("staccato", "spiccato")          # short -> detached
    if gap_to_next is not None and gap_to_next < 0.06:
        return ("legato",)                       # connected -> no re-attack
    return ("sustain (looped)", "sustain")       # held


def notes_from_midi(path: str):
    """Extract (t_sec, dur_sec, pitch, vel) from a MIDI file."""
    mid = mido.MidiFile(path)
    t = 0.0
    ongoing = {}
    notes = []
    for msg in mid:
        t += msg.time
        if msg.type == "note_on" and msg.velocity > 0:
            ongoing[(msg.channel, msg.note)] = (t, msg.velocity)
        elif msg.type == "note_off" or (msg.type == "note_on" and msg.velocity == 0):
            key = (msg.channel, msg.note)
            if key in ongoing:
                st, v = ongoing.pop(key)
                notes.append((st, max(0.05, t - st), msg.note, v))
    return notes


def _cc1_curve(t, dur, vel):
    """Musical CC1 (=SSO dynamics) points for one note: soft attack, fill to a
    velocity-based body, a gentle swell on long notes, then a release dip."""
    base = int(max(35, min(116, 48 + (vel - 40) * 0.7)))
    pts = []
    atk = min(0.25, dur * 0.4)
    pts.append((t, max(20, base - 16)))                       # soft attack
    pts.append((t + atk, base))                               # reach body
    if dur > 1.2:                                             # arch on long notes
        pts.append((t + dur * 0.5, min(120, base + 9)))
        pts.append((t + dur * 0.8, base))
    pts.append((t + max(0.0, dur - 0.14), max(18, base - 12)))  # release dip
    return pts


def write_cc1_midi(notes, out_midi: str, tempo_bpm: float = 120.0) -> str:
    mid = mido.MidiFile(ticks_per_beat=PPQ)
    tr = mido.MidiTrack(); mid.tracks.append(tr)
    tempo = mido.bpm2tempo(tempo_bpm)
    spt = (tempo / 1e6) / PPQ
    tr.append(mido.MetaMessage("set_tempo", tempo=tempo, time=0))

    abs_events = []  # (tick, order, kind, note/cc, val)
    for t, dur, pitch, vel in notes:
        on = int(round(t / spt)); off = max(on + 1, int(round((t + dur) / spt)))
        abs_events.append((on, 1, "note_on", pitch, vel))
        abs_events.append((off, 0, "note_off", pitch, 0))
        for ct, cv in _cc1_curve(t, dur, vel):
            abs_events.append((int(round(ct / spt)), 2, "cc", 1, max(0, min(127, cv))))
    abs_events.sort(key=lambda e: (e[0], e[1]))

    prev = 0
    for tick, _o, kind, a, b in abs_events:
        dt = max(0, tick - prev); prev = tick
        if kind == "cc":
            tr.append(mido.Message("control_change", control=a, value=b, time=dt))
        else:
            tr.append(mido.Message(kind, note=a, velocity=b, time=dt))
    mid.save(out_midi)
    return out_midi


def write_articulated_midi(notes, ks_map, out_midi: str, tempo_bpm: float = 120.0) -> str:
    """Like write_cc1_midi but picks a per-note articulation (legato / staccato /
    sustain) via keyswitch notes, and overlaps legato notes so the bow connects
    instead of re-attacking every note."""
    mid = mido.MidiFile(ticks_per_beat=PPQ)
    tr = mido.MidiTrack(); mid.tracks.append(tr)
    tempo = mido.bpm2tempo(tempo_bpm)
    spt = (tempo / 1e6) / PPQ
    tr.append(mido.MetaMessage("set_tempo", tempo=tempo, time=0))

    seq = sorted(notes, key=lambda n: n[0])
    abs_events = []
    for i, (t, dur, pitch, vel) in enumerate(seq):
        nxt = seq[i + 1][0] if i + 1 < len(seq) else None
        gap = (nxt - (t + dur)) if nxt is not None else None
        arts = _choose_articulation(dur, gap)
        ks = _ks_note(ks_map, *arts) if ks_map else None
        legato = "legato" in arts[0]
        dur_eff = dur
        if legato and nxt is not None:
            dur_eff = (nxt - t) + 0.06           # overlap into the next note
        on = int(round(t / spt))
        off = max(on + 1, int(round((t + dur_eff) / spt)))
        if ks is not None:                       # set articulation just before the note
            kon = max(0, on - 6)
            abs_events.append((kon, 0, "note_on", ks, 1))
            abs_events.append((on + 2, 0, "note_off", ks, 0))
        abs_events.append((on, 1, "note_on", pitch, vel))
        abs_events.append((off, 0, "note_off", pitch, 0))
        for ct, cv in _cc1_curve(t, dur, vel):
            abs_events.append((int(round(ct / spt)), 2, "cc", 1, max(0, min(127, cv))))
    abs_events.sort(key=lambda e: (e[0], e[1]))

    prev = 0
    for tick, _o, kind, a, b in abs_events:
        dt = max(0, tick - prev); prev = tick
        if kind == "cc":
            tr.append(mido.Message("control_change", control=a, value=b, time=dt))
        else:
            tr.append(mido.Message(kind, note=a, velocity=b, time=dt))
    mid.save(out_midi)
    return out_midi


def render_to_wav(notes, instrument: str, wav_path: str,
                  samplerate: int = 44100, articulated: bool = False) -> str:
    """Render notes through one SSO instrument to a raw WAV (no normalisation),
    for mixing multiple tracks together (see orchestra.py).

    articulated: use the SSO keyswitch patch + per-note legato/staccato/sustain."""
    if instrument not in SFZ:
        raise ValueError(f"No SSO SFZ for '{instrument}'. Have: {list(SFZ)}")
    sfz_rel = SFZ[instrument]
    midi_path = wav_path + ".mid"
    ks_rel = ks_path_for(sfz_rel) if articulated else None
    if ks_rel:
        sfz = os.path.join(SSO_DIR, ks_rel)
        write_articulated_midi(notes, parse_keyswitches(sfz), midi_path)
    else:
        sfz = os.path.join(SSO_DIR, sfz_rel)
        write_cc1_midi(notes, midi_path)
    subprocess.run([SFIZZ_BIN, "--sfz", sfz, "--midi", midi_path,
                    "--wav", wav_path, "-s", str(samplerate), "--use-eot"],
                   check=True, capture_output=True, text=True)
    try:
        os.remove(midi_path)
    except OSError:
        pass
    return wav_path


def render(notes, instrument: str, out_stem: str,
           samplerate: int = 44100, normalize: bool = True,
           articulated: bool = False) -> str:
    if instrument not in SFZ:
        raise ValueError(f"No SSO string SFZ for '{instrument}'. Have: {list(SFZ)}")
    if not os.path.exists(SFIZZ_BIN):
        raise RuntimeError(f"sfizz_render not built at {SFIZZ_BIN}")
    midi_path = out_stem + ".sfizz.mid"
    wav_path = out_stem + ".wav"
    mp3_path = out_stem + ".mp3"
    ks_rel = ks_path_for(SFZ[instrument]) if articulated else None
    if ks_rel:
        sfz = os.path.join(SSO_DIR, ks_rel)
        write_articulated_midi(notes, parse_keyswitches(sfz), midi_path)
    else:
        sfz = os.path.join(SSO_DIR, SFZ[instrument])
        write_cc1_midi(notes, midi_path)
    subprocess.run([SFIZZ_BIN, "--sfz", sfz, "--midi", midi_path,
                    "--wav", wav_path, "-s", str(samplerate), "--use-eot"],
                   check=True, capture_output=True, text=True)
    af = ["-af", "loudnorm=I=-16:TP=-1.5:LRA=11"] if normalize else []
    subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-i", wav_path, *af,
                    "-codec:a", "libmp3lame", "-q:a", "3", mp3_path], check=True)
    try:
        os.remove(wav_path)
    except OSError:
        pass
    return mp3_path


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="Render a MIDI through sfizz + SSO strings.")
    ap.add_argument("midi")
    ap.add_argument("--instrument", default="cello", choices=list(SFZ))
    ap.add_argument("-o", "--out-stem", default="out/sfizz_render")
    args = ap.parse_args()
    os.makedirs(os.path.dirname(os.path.abspath(args.out_stem)), exist_ok=True)
    notes = notes_from_midi(args.midi)
    mp3 = render(notes, args.instrument, args.out_stem)
    print(f"notes: {len(notes)} -> {mp3}")
