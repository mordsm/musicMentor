"""Optional local Windows Hebrew speech, with no network service."""
import base64
import subprocess
import sys


_SCRIPT = r'''
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer
try {
    $voice = $synth.GetInstalledVoices() | Where-Object { $_.Enabled -and $_.VoiceInfo.Culture.TwoLetterISOLanguageName -eq 'he' } | Select-Object -First 1
    if ($null -eq $voice) { throw 'No installed Hebrew voice' }
    $synth.SelectVoice($voice.VoiceInfo.Name)
    $encoded = [Console]::In.ReadToEnd()
    $message = [System.Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($encoded))
    $synth.Speak($message)
} finally { $synth.Dispose() }
'''


class SpeechUnavailable(RuntimeError):
    pass


def speak_hebrew(text: str, *, runner=subprocess.run, platform=None):
    if (platform or sys.platform) != "win32":
        raise SpeechUnavailable("Windows local speech is unavailable on this platform")
    if not text.strip():
        return
    command = base64.b64encode(_SCRIPT.encode("utf-16-le")).decode("ascii")
    payload = base64.b64encode(text.encode("utf-8")).decode("ascii")
    try:
        result = runner(["powershell.exe", "-NoProfile", "-NonInteractive", "-EncodedCommand", command],
                        input=payload, text=True, capture_output=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise SpeechUnavailable("Local speech could not start or timed out") from exc
    if result.returncode:
        raise SpeechUnavailable("No usable local Hebrew voice or speech device")
