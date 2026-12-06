"""Synthetic imperfect performance generation for benchmarks."""

from __future__ import annotations

import random
from dataclasses import replace

from app.melody.models import Melody, NoteEvent


MUTATION_TYPES = (
    "transposition",
    "missing_note",
    "extra_note",
    "wrong_note",
    "partial_sequence",
    "different_start",
    "tempo_variation",
)


def mutate_melody(melody: Melody, mutation_type: str, seed: int) -> Melody:
    rng = random.Random(seed)
    notes = list(melody.notes)
    source_start_index = 0

    if mutation_type == "transposition":
        shift = rng.choice([-5, -3, 2, 4, 7])
        notes = [replace(note, pitch=note.pitch + shift) for note in notes]
    elif mutation_type == "missing_note" and len(notes) > 4:
        del notes[rng.randrange(1, len(notes) - 1)]
    elif mutation_type == "extra_note" and len(notes) > 2:
        index = rng.randrange(1, len(notes))
        pitch = notes[index - 1].pitch + rng.choice([-2, -1, 1, 2])
        notes.insert(index, NoteEvent(pitch=pitch, duration=notes[index - 1].duration))
    elif mutation_type == "wrong_note" and len(notes) > 2:
        index = rng.randrange(1, len(notes) - 1)
        notes[index] = replace(notes[index], pitch=notes[index].pitch + rng.choice([-3, -2, 2, 3]))
    elif mutation_type == "partial_sequence" and len(notes) > 5:
        length = max(4, int(len(notes) * 0.65))
        start = rng.randrange(0, len(notes) - length + 1)
        source_start_index = start
        notes = notes[start : start + length]
    elif mutation_type == "different_start" and len(notes) > 5:
        start = rng.randrange(1, max(2, len(notes) // 2))
        source_start_index = start
        notes = notes[start:]
    elif mutation_type == "tempo_variation":
        factor = rng.choice([0.7, 0.85, 1.2, 1.4])
        notes = [replace(note, duration=note.duration * factor) for note in notes]
    else:
        raise ValueError(f"unsupported mutation type: {mutation_type}")

    return Melody.from_notes(
        melody_id=f"{melody.melody_id}_{mutation_type}_{seed}",
        title=f"{melody.title} ({mutation_type})",
        notes=tuple(notes),
        composer=melody.composer,
        source="synthetic_mutation",
        metadata={
            "reference_melody_id": melody.melody_id,
            "mutation_type": mutation_type,
            "source_start_index": source_start_index,
        },
    )


def benchmark_queries(melodies: list[Melody], variations_per_melody: int = 5) -> list[Melody]:
    queries = []
    for melody_index, melody in enumerate(melodies):
        for variation_index in range(variations_per_melody):
            mutation_type = MUTATION_TYPES[(melody_index + variation_index) % len(MUTATION_TYPES)]
            seed = melody_index * 100 + variation_index
            queries.append(mutate_melody(melody, mutation_type, seed))
    return queries
