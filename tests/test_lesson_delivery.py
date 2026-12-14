from app.lesson.delivery import deliver_feedback
from app.speech import SpeechUnavailable


def test_text_remains_available_when_speech_fails():
    output = []
    def unavailable(_):
        raise SpeechUnavailable("missing voice")
    assert not deliver_feedback("feedback", speech=True, speaker=unavailable, output=output.append)
    assert output == ["feedback", "Hebrew speech unavailable; continuing with text."]


def test_speech_called_after_text():
    order = []
    assert deliver_feedback("feedback", speech=True, speaker=lambda text: order.append("speech"), output=lambda text: order.append("text"))
    assert order == ["text", "speech"]


def test_interactive_wires_speech_to_feedback(monkeypatch, capsys):
    from tools import interactive_lesson
    commands = iter(["תרגל", "עצור"])
    calls = []
    monkeypatch.setattr("builtins.input", lambda *args: next(commands))
    monkeypatch.setattr(interactive_lesson, "deliver_feedback", lambda text, speech=False: calls.append((text, speech)) or True)
    assert interactive_lesson.main(["--speak"]) == 0
    assert len(calls) == 1 and calls[0][1] is True
    assert "כל התווים" in calls[0][0]


def test_delivery_default_uses_onecore_backend():
    from app.lesson import delivery
    assert delivery.deliver_feedback.__kwdefaults__["speaker"].__name__ == "speak_hebrew_winrt"
