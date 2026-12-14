"""Pitch-wise maximum-cardinality onset matching with minimum total error."""
from math import isfinite


def match_notes(expected, actual, tolerance):
    if not isfinite(tolerance) or tolerance <= 0:
        raise ValueError("onset tolerance must be finite and positive")
    pairs = []
    pitches = sorted({note.pitch for note in expected} & {note.pitch for note in actual})
    for pitch in pitches:
        ref = sorted(((i, note.start_time) for i, note in enumerate(expected) if note.pitch == pitch), key=lambda x: x[1])
        det = sorted(((i, note.start_time) for i, note in enumerate(actual) if note.pitch == pitch), key=lambda x: x[1])
        rows, cols = len(ref), len(det)
        dp = [[(0, 0.0)] * (cols + 1) for _ in range(rows + 1)]
        operation = [[None] * (cols + 1) for _ in range(rows + 1)]
        for i in range(1, rows + 1):
            for j in range(1, cols + 1):
                choices = [(dp[i - 1][j], "reference"), (dp[i][j - 1], "detected")]
                error = abs(ref[i - 1][1] - det[j - 1][1])
                if error <= tolerance:
                    count, cost = dp[i - 1][j - 1]
                    choices.append(((count + 1, cost + error), "match"))
                score, op = max(choices, key=lambda item: (item[0][0], -item[0][1]))
                dp[i][j], operation[i][j] = score, op
        i, j = rows, cols
        while i and j:
            op = operation[i][j]
            if op == "match":
                pairs.append((ref[i - 1][0], det[j - 1][0]))
                i -= 1
                j -= 1
            elif op == "reference":
                i -= 1
            else:
                j -= 1
    return tuple(sorted(pairs))
