"""List local audio devices without opening a stream."""
from dataclasses import dataclass


@dataclass(frozen=True)
class AudioDevice:
    index: int
    name: str
    input_channels: int
    output_channels: int
    default_input: bool
    default_output: bool


def list_audio_devices():
    try:
        import sounddevice
    except ImportError as exc:
        raise RuntimeError("device listing requires the 'microphone' extra") from exc
    devices = sounddevice.query_devices()
    defaults = sounddevice.default.device
    return tuple(AudioDevice(i, item["name"], item["max_input_channels"], item["max_output_channels"],
                             i == defaults[0], i == defaults[1])
                 for i, item in enumerate(devices)
                 if item["max_input_channels"] or item["max_output_channels"])


def format_audio_devices(devices):
    if not devices:
        return "No audio input or output devices found."
    return "\n".join(f"{d.index}: {d.name} | input={d.input_channels} output={d.output_channels}"
                     f"{' default-input' if d.default_input else ''}"
                     f"{' default-output' if d.default_output else ''}" for d in devices)
