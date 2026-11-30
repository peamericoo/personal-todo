#!/usr/bin/env python3
"""Gera os sons do app (marimba sintetizada). Uso: python3 tools/make_sounds.py desktop/"""
import math, random, struct, sys, wave

RATE = 44100
random.seed(7)


def mallet(freq, start, dur, amp=1.0):
    """Nota de marimba: parciais inarmônicos com decaimento próprio + ataque de baqueta."""
    partials = [(1.0, 1.0, 0.55), (3.93, 0.30, 0.10), (9.2, 0.09, 0.035), (2.0, 0.05, 0.25)]
    out = []
    n = int(dur * RATE)
    noise = 0.0
    for i in range(n):
        t = i / RATE
        attack = min(1.0, t / 0.0025)
        v = 0.0
        for ratio, a, tau in partials:
            v += a * math.sin(2 * math.pi * freq * ratio * t) * math.exp(-t / tau)
        if t < 0.006:  # transiente da baqueta, filtrado
            noise = 0.7 * noise + 0.3 * (random.random() * 2 - 1)
            v += noise * 0.35 * (1 - t / 0.006)
        out.append(v * attack * amp)
    return start, out


def mix(notes, total, reverb=0.18):
    buf = [0.0] * int(total * RATE)
    for start, samples in notes:
        o = int(start * RATE)
        for i, v in enumerate(samples):
            if o + i < len(buf):
                buf[o + i] += v
    # Reverb curta: três combs amortecidos.
    wet = buf[:]
    for delay_ms, g in [(29.7, 0.55), (37.1, 0.5), (41.1, 0.45)]:
        d = int(delay_ms / 1000 * RATE)
        comb = [0.0] * len(buf)
        for i in range(len(buf)):
            comb[i] = buf[i] + (g * comb[i - d] if i >= d else 0)
        wet = [w + c * reverb / 3 for w, c in zip(wet, comb)]
    peak = max(abs(x) for x in wet) or 1
    fade = int(0.03 * RATE)
    for i in range(fade):
        wet[-1 - i] *= i / fade
    return [x / peak * 0.62 for x in wet]


def save(path, samples):
    with wave.open(path, 'wb') as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(RATE)
        w.writeframes(b''.join(struct.pack('<h', int(max(-1, min(1, s)) * 32767)) for s in samples))


def note(name):
    names = {'C': -9, 'D': -7, 'E': -5, 'F': -4, 'G': -2, 'A': 0, 'B': 2}
    return 440 * 2 ** ((names[name[0]] + 12 * (int(name[-1]) - 4)) / 12)


if __name__ == '__main__':
    out = sys.argv[1] if len(sys.argv) > 1 else 'desktop/'
    save(out + 'complete.wav', mix([mallet(note('E5'), 0, 0.9, 0.8), mallet(note('B5'), 0.085, 0.9, 1.0)], 1.0))
    save(out + 'drop.wav', mix([mallet(note('G4'), 0, 0.22, 0.6)], 0.24, reverb=0.05))
    save(out + 'milestone.wav', mix([mallet(note(n), i * 0.075, 1.3, 0.7 + i * 0.1) for i, n in enumerate(['C5', 'E5', 'G5', 'C6'])], 1.6))
    print('ok')
