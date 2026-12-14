import numpy as np
from app.evaluation.live_synthetic import events_from_samples, generated_cases


def test_simulation_can_stop_on_first_note():
    case = generated_cases()[0]
    seen = []
    notes, times = events_from_samples(case.samples, case.sample_rate, on_note=lambda note, t: seen.append(note.pitch) or True)
    assert seen == [60] and len(notes) == len(times) == 1


def test_generated_music_uses_expected_frame_rate():
    from tools.voice_lesson_simulation import generated_music
    samples = generated_music([69, 69], rate=16000)
    assert samples.ndim == 1 and samples.dtype.name == "float32"
    assert len(samples) == round(1.5 * 16000)


def test_generated_demo_has_sound_and_bounded_output():
    from tools.voice_lesson_simulation import generated_music
    from app.playback import render_demonstration
    from app.melody.models import Melody
    notes = Melody.from_pitches("x", "x", [60, 62]).notes
    assert len(render_demonstration(notes)) > 0
    assert len(generated_music([60, 62])) > 0
