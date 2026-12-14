"""MIDI input normalization, pygame.midi adapter, and loopback event bridge."""

from app.midi.bridge import MidiBridgeService, MidiConnectionStatus
from app.midi.normalizer import (
    NormalizedMidiEvent,
    MidiStreamNormalizer,
    SYSTEM_REALTIME_STATUSES,
)
from app.midi.pygame_adapter import (
    MidiDeviceInfo,
    PygameMidiInput,
    find_input_device_by_name,
    list_midi_input_devices,
)

__all__ = [
    "MidiBridgeService",
    "MidiConnectionStatus",
    "MidiDeviceInfo",
    "MidiStreamNormalizer",
    "NormalizedMidiEvent",
    "PygameMidiInput",
    "SYSTEM_REALTIME_STATUSES",
    "find_input_device_by_name",
    "list_midi_input_devices",
]
