"""Print feedback even when optional speech is unavailable."""
from app.speech import SpeechUnavailable
from app.speech.winrt import speak_hebrew_winrt


def deliver_feedback(text, *, speech=False, speaker=speak_hebrew_winrt, output=print):
    output(text)
    if not speech:
        return False
    try:
        speaker(text)
    except SpeechUnavailable:
        output("Hebrew speech unavailable; continuing with text.")
        return False
    return True
