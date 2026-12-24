import re

FILLER_RE = re.compile(r"\b(u+m+|u+h+|erm+|you know|i mean|sort of|kind of|basically)\b", re.I)

def measure(transcript, words, duration, time_to_start, like_count=0):
    likes_in_text = len(re.findall(r"\blike\b", transcript, re.I))
    fillers = len(FILLER_RE.findall(transcript)) + max(0, min(like_count, likes_in_text))
    minutes = max(duration, 1) / 60
    pauses = [round(b["s"] - a["e"], 1) for a, b in zip(words, words[1:]) if b["s"] - a["e"] >= 3]
    return {
        "fillers": fillers,
        "fillers_per_min": round(fillers / minutes, 1),
        "filler_flag": fillers / minutes > 5,
        "length": round(duration),
        "length_flag": "short" if duration < 30 else "long" if duration > 120 else "",
        "time_to_start": round(time_to_start, 1),
        "start_flag": time_to_start > 10,
        "pauses": len(pauses),
        "longest_pause": max(pauses, default=0),
        "wpm": round(len(transcript.split()) / minutes),
    }
