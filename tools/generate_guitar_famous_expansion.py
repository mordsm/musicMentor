"""Generate public-domain guitar-famous MIDI seed sketches."""

from __future__ import annotations

import json
from pathlib import Path

import mido
from mido import Message, MetaMessage, MidiFile, MidiTrack


TUNES = (
    ("greensleeves-guitar.mid", "Greensleeves", "Traditional", (69, 71, 72, 74, 76, 74, 72, 69, 67, 69, 71, 67, 64, 67, 69, 71)),
    ("scarborough-fair-guitar.mid", "Scarborough Fair", "Traditional", (62, 62, 69, 69, 64, 66, 62, 57, 60, 62, 64, 60, 62, 57, 55, 57)),
    ("house-of-the-rising-sun-guitar.mid", "House of the Rising Sun", "Traditional", (57, 60, 64, 69, 72, 76, 72, 69, 64, 60, 57, 60, 64, 69, 72, 69)),
    ("malaguena-guitar.mid", "Malaguena", "Traditional", (64, 65, 64, 63, 64, 60, 64, 65, 67, 65, 64, 63, 64, 60, 59, 60)),
    ("lagrima-tarrega-guitar.mid", "Lagrima", "F. Tarrega", (64, 68, 71, 76, 75, 76, 71, 68, 64, 68, 72, 76, 74, 72, 71, 68)),
    ("adelita-tarrega-guitar.mid", "Adelita", "F. Tarrega", (69, 72, 76, 81, 79, 77, 76, 72, 69, 71, 72, 76, 74, 72, 71, 69)),
    ("capricho-arabe-guitar.mid", "Capricho Arabe", "F. Tarrega", (64, 65, 68, 71, 72, 71, 68, 65, 64, 62, 64, 65, 68, 65, 64, 62)),
    ("recuerdos-de-la-alhambra-guitar.mid", "Recuerdos de la Alhambra", "F. Tarrega", (76, 76, 76, 74, 72, 71, 72, 74, 76, 76, 76, 79, 77, 76, 74, 72)),
    ("study-in-e-minor-tarrega-guitar.mid", "Study in E Minor", "F. Tarrega", (64, 67, 71, 76, 71, 67, 64, 59, 64, 67, 71, 74, 71, 67, 64, 59)),
    ("gran-vals-tarrega-guitar.mid", "Gran Vals", "F. Tarrega", (76, 74, 72, 71, 72, 74, 76, 79, 77, 76, 74, 72, 71, 69, 71, 72)),
    ("bouree-in-e-minor-bach-guitar.mid", "Bourree in E Minor", "J. S. Bach", (64, 67, 71, 76, 74, 72, 71, 69, 67, 69, 71, 72, 71, 69, 67, 64)),
    ("jesu-joy-of-mans-desiring-guitar.mid", "Jesu, Joy of Man's Desiring", "J. S. Bach", (67, 69, 71, 72, 74, 72, 71, 69, 67, 64, 67, 69, 71, 69, 67, 64)),
    ("air-on-g-string-guitar.mid", "Air on the G String", "J. S. Bach", (74, 76, 77, 79, 81, 79, 77, 76, 74, 72, 71, 72, 74, 76, 74, 72)),
    ("minuet-in-g-bach-guitar.mid", "Minuet in G", "J. S. Bach", (67, 72, 74, 76, 77, 79, 81, 79, 77, 76, 74, 72, 71, 72, 74, 76)),
    ("ave-maria-schubert-guitar.mid", "Ave Maria", "F. Schubert", (67, 72, 71, 72, 76, 74, 72, 71, 69, 67, 69, 71, 72, 74, 72, 71)),
    ("swan-lake-theme-guitar.mid", "Swan Lake Theme", "P. Tchaikovsky", (69, 74, 76, 77, 76, 74, 72, 71, 69, 71, 72, 74, 72, 71, 69, 66)),
    ("dance-of-the-sugar-plum-fairy-guitar.mid", "Dance of the Sugar Plum Fairy", "P. Tchaikovsky", (76, 75, 76, 72, 75, 71, 72, 68, 71, 67, 68, 64, 67, 63, 64, 60)),
    ("blue-danube-guitar.mid", "The Blue Danube", "J. Strauss II", (67, 67, 71, 74, 74, 72, 72, 76, 79, 79, 77, 77, 76, 74, 72, 71)),
    ("radetzky-march-guitar.mid", "Radetzky March", "J. Strauss Sr.", (67, 67, 67, 69, 71, 72, 71, 69, 67, 72, 72, 72, 74, 76, 77, 76)),
    ("ode-to-joy-guitar.mid", "Ode to Joy", "L. van Beethoven", (64, 64, 65, 67, 67, 65, 64, 62, 60, 60, 62, 64, 64, 62, 62, 64)),
    ("moonlight-sonata-guitar.mid", "Moonlight Sonata", "L. van Beethoven", (68, 71, 75, 68, 71, 75, 68, 71, 75, 69, 72, 76, 69, 72, 76, 69)),
    ("pathetique-theme-guitar.mid", "Pathetique Sonata Theme", "L. van Beethoven", (68, 67, 68, 70, 71, 70, 68, 67, 65, 63, 65, 67, 68, 67, 65, 63)),
    ("turkish-march-mozart-guitar.mid", "Turkish March", "W. A. Mozart", (71, 69, 68, 69, 72, 74, 76, 74, 72, 71, 72, 71, 69, 68, 69, 71)),
    ("eine-kleine-nachtmusik-guitar.mid", "Eine Kleine Nachtmusik", "W. A. Mozart", (67, 74, 74, 67, 74, 74, 67, 74, 79, 78, 76, 74, 72, 71, 69, 67)),
    ("la-ci-darem-la-mano-guitar.mid", "La ci darem la mano", "W. A. Mozart", (67, 69, 71, 72, 74, 72, 71, 69, 67, 67, 69, 71, 72, 71, 69, 67)),
    ("canon-in-d-guitar.mid", "Canon in D", "J. Pachelbel", (66, 62, 63, 59, 61, 57, 61, 62, 66, 69, 71, 74, 73, 74, 71, 69)),
    ("vivaldi-spring-guitar.mid", "Spring", "A. Vivaldi", (76, 76, 76, 74, 72, 72, 72, 71, 69, 69, 69, 67, 69, 71, 72, 74)),
    ("vivaldi-winter-guitar.mid", "Winter", "A. Vivaldi", (76, 75, 76, 75, 76, 75, 76, 72, 74, 72, 71, 69, 68, 69, 71, 72)),
    ("vivaldi-largo-guitar.mid", "Largo from Winter", "A. Vivaldi", (64, 67, 71, 76, 74, 72, 71, 69, 67, 64, 67, 71, 74, 72, 71, 69)),
    ("greensleeves-variations-guitar.mid", "Greensleeves Variations", "Traditional", (69, 71, 72, 74, 76, 79, 76, 74, 72, 71, 69, 67, 64, 67, 69, 71)),
    ("romance-de-amor-guitar.mid", "Romance de Amor", "Anonymous", (71, 40, 59, 55, 71, 59, 55, 69, 59, 55, 67, 40, 59, 55, 66, 64)),
    ("asturias-guitar.mid", "Asturias", "I. Albeniz", (64, 76, 64, 75, 64, 76, 64, 75, 64, 74, 64, 72, 64, 71, 64, 69)),
    ("granada-guitar.mid", "Granada", "I. Albeniz", (64, 68, 71, 76, 79, 76, 74, 72, 71, 68, 64, 68, 71, 74, 72, 71)),
    ("cataluna-guitar.mid", "Cataluna", "I. Albeniz", (69, 72, 76, 77, 76, 72, 69, 64, 67, 71, 74, 76, 74, 71, 67, 64)),
    ("leyenda-guitar.mid", "Leyenda", "I. Albeniz", (64, 76, 64, 76, 64, 75, 64, 75, 64, 74, 64, 72, 64, 71, 64, 69)),
    ("gymnopedie-no1-guitar.mid", "Gymnopedie No. 1", "E. Satie", (74, 76, 77, 81, 79, 77, 76, 74, 72, 71, 72, 74, 76, 74, 72, 71)),
    ("gnossienne-no1-guitar.mid", "Gnossienne No. 1", "E. Satie", (64, 67, 70, 71, 70, 67, 64, 62, 64, 67, 70, 74, 72, 70, 67, 64)),
    ("clair-de-lune-guitar.mid", "Clair de Lune", "C. Debussy", (68, 72, 75, 80, 79, 77, 75, 72, 70, 68, 70, 72, 75, 72, 70, 68)),
    ("reverie-debussy-guitar.mid", "Reverie", "C. Debussy", (72, 76, 79, 83, 81, 79, 76, 72, 71, 72, 76, 79, 81, 79, 76, 72)),
    ("nocturne-op9-no2-guitar.mid", "Nocturne Op. 9 No. 2", "F. Chopin", (70, 72, 74, 77, 76, 74, 72, 70, 69, 70, 72, 74, 72, 70, 69, 67)),
    ("prelude-in-e-minor-chopin-guitar.mid", "Prelude in E Minor", "F. Chopin", (64, 63, 64, 66, 67, 66, 64, 63, 62, 60, 62, 64, 63, 62, 60, 59)),
    ("tristesse-chopin-guitar.mid", "Tristesse", "F. Chopin", (64, 68, 71, 76, 75, 76, 78, 79, 76, 74, 72, 71, 69, 68, 69, 71)),
    ("habanera-guitar.mid", "Habanera", "G. Bizet", (62, 61, 62, 64, 66, 64, 62, 61, 59, 57, 59, 61, 62, 61, 59, 57)),
    ("toreador-song-guitar.mid", "Toreador Song", "G. Bizet", (67, 67, 67, 69, 71, 72, 71, 69, 67, 64, 67, 69, 71, 69, 67, 64)),
    ("morning-mood-guitar.mid", "Morning Mood", "E. Grieg", (67, 64, 62, 60, 62, 64, 67, 64, 67, 69, 71, 69, 67, 64, 62, 60)),
    ("hall-of-the-mountain-king-guitar.mid", "In the Hall of the Mountain King", "E. Grieg", (57, 59, 60, 62, 64, 60, 64, 63, 59, 63, 62, 58, 62, 57, 59, 60)),
    ("sor-study-in-b-minor-guitar.mid", "Study in B Minor", "F. Sor", (59, 62, 66, 71, 66, 62, 59, 54, 59, 62, 66, 69, 66, 62, 59, 54)),
    ("sor-andante-guitar.mid", "Andante", "F. Sor", (64, 67, 71, 72, 71, 69, 67, 64, 62, 64, 67, 69, 67, 64, 62, 59)),
    ("carcassi-study-in-a-minor-guitar.mid", "Study in A Minor", "M. Carcassi", (69, 72, 76, 81, 76, 72, 69, 64, 69, 72, 76, 79, 76, 72, 69, 64)),
    ("giuliani-allegro-guitar.mid", "Allegro", "M. Giuliani", (64, 67, 71, 76, 79, 76, 71, 67, 64, 67, 71, 74, 77, 74, 71, 67)),
)


def main() -> None:
    out_dir = Path("data") / "raw" / "guitar_famous"
    out_dir.mkdir(parents=True, exist_ok=True)
    metadata: dict[str, dict[str, str]] = {}
    for filename, title, composer, motif in TUNES:
        write_midi(out_dir / filename, title, motif)
        metadata[filename] = {"title": title, "composer": composer}
    metadata_path = out_dir / "metadata.json"
    existing = {}
    if metadata_path.exists():
        existing = json.loads(metadata_path.read_text(encoding="utf-8"))
    existing.update(metadata)
    metadata_path.write_text(json.dumps(existing, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"generated={len(TUNES)} metadata={metadata_path}")


def write_midi(path: Path, title: str, motif: tuple[int, ...]) -> None:
    mid = MidiFile(ticks_per_beat=480)
    meta = MidiTrack()
    mid.tracks.append(meta)
    meta.append(MetaMessage("track_name", name=title, time=0))
    meta.append(MetaMessage("set_tempo", tempo=mido.bpm2tempo(92), time=0))

    track = MidiTrack()
    mid.tracks.append(track)
    track.append(Message("program_change", program=24, channel=0, time=0))
    basses = (40, 45, 47, 52)
    first = True
    for index, pitch in enumerate(motif):
        if index % 4 == 0:
            _append_note(track, basses[(index // 4) % len(basses)], 160, first=first, velocity=56)
            first = False
        _append_note(track, pitch, 240, first=first, velocity=76)
        first = False
    track.append(MetaMessage("end_of_track", time=0))
    mid.save(path)


def _append_note(track: MidiTrack, pitch: int, duration: int, *, first: bool, velocity: int) -> None:
    track.append(Message("note_on", note=pitch, velocity=velocity, channel=0, time=0 if first else 0))
    track.append(Message("note_off", note=pitch, velocity=0, channel=0, time=duration))


if __name__ == "__main__":
    main()
