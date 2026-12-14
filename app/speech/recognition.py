"""Local Hebrew speech input, explicitly bounded and held in memory."""
from pathlib import Path


class SpeechInputUnavailable(RuntimeError):
    pass


class LocalHebrewSpeechInput:
    def __init__(self, model_path, *, device=None, model_factory=None, recorder=None):
        path = Path(model_path)
        if not path.is_dir():
            raise SpeechInputUnavailable("An existing local faster-whisper model directory is required")
        if model_factory is None:
            try:
                from faster_whisper import WhisperModel
            except ImportError as exc:
                raise SpeechInputUnavailable("Install the 'voice' extra for speech recognition") from exc
            model_factory = WhisperModel
        self.model = model_factory(str(path), device="cpu", compute_type="int8", local_files_only=True)
        self.device = device
        self.recorder = recorder

    def listen(self, *, seconds=4, sample_rate=16000):
        if not 0 < seconds <= 10:
            raise ValueError("speech capture must be between 0 and 10 seconds")
        if self.recorder is None:
            import sounddevice
            def record(count, rate, device):
                try:
                    return sounddevice.rec(count, samplerate=rate, channels=1, dtype="float32", device=device, blocking=True)
                finally:
                    sounddevice.stop()
        else:
            record = self.recorder
        samples = record(round(seconds * sample_rate), sample_rate, self.device).reshape(-1)
        return self.transcribe_samples(samples)

    def transcribe_samples(self, samples):
        segments, _ = self.model.transcribe(samples, language="he", beam_size=5, vad_filter=True)
        return " ".join(segment.text.strip() for segment in segments).strip()
