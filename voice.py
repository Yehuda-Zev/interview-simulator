"""Remove other people's words from a transcript."""

def only_candidate(text, words, segments):
    """Returns (text, words, ignored_text). Keeps everything if the voice wasn't matched."""
    mine = [s for s in segments if s["speaker"] == "candidate"]
    others = [s for s in segments if s["speaker"] != "candidate"]
    if not mine or not others:
        return text, words, ""

    def inside(word, segs):
        middle = (word["s"] + word["e"]) / 2
        return any(s["start"] <= middle <= s["end"] for s in segs)

    # a word is dropped only if it is clearly someone else's: overlaps count as yours
    keep = [not inside(w, others) or inside(w, mine) for w in words]
    if all(keep) or not any(keep):
        return text, words, ""

    # cut the original text at word boundaries so punctuation survives
    starts, pos = [], 0
    for w in words:
        at = text.lower().find(w["w"].strip().lower(), pos)
        at = pos if at < 0 else at
        starts.append(at)
        pos = at + len(w["w"].strip())
    pieces = [text[a:b].strip() for a, b in zip(starts, starts[1:] + [len(text)])]
    return (" ".join(p for p, k in zip(pieces, keep) if k),
            [w for w, k in zip(words, keep) if k],
            " ".join(p for p, k in zip(pieces, keep) if not k))
