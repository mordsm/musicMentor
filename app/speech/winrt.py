"""Synthesize installed Windows OneCore Hebrew speech in memory."""
import base64
import io
import subprocess
import sys
from app.speech import SpeechUnavailable

_SCRIPT = r'''
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
[void][Windows.Media.SpeechSynthesis.SpeechSynthesizer,Windows.Media.SpeechSynthesis,ContentType=WindowsRuntime]
[void][Windows.Media.SpeechSynthesis.SpeechSynthesisStream,Windows.Media.SpeechSynthesis,ContentType=WindowsRuntime]
$voice = [Windows.Media.SpeechSynthesis.SpeechSynthesizer]::AllVoices | Where-Object { $_.Language -match '^he(-|$)' } | Select-Object -First 1
if ($null -eq $voice) { throw 'No installed Hebrew OneCore voice' }
$synth = New-Object Windows.Media.SpeechSynthesis.SpeechSynthesizer
$synth.Voice = $voice
try {
    $encoded = [Console]::In.ReadToEnd()
    $message = [System.Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($encoded))
    $op = $synth.SynthesizeTextToStreamAsync($message)
    $method = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
        $_.Name -eq 'AsTask' -and $_.IsGenericMethodDefinition -and $_.GetParameters().Count -eq 1 -and
        $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
    } | Select-Object -First 1
    $task = $method.MakeGenericMethod([Windows.Media.SpeechSynthesis.SpeechSynthesisStream]).Invoke($null, @($op))
    $task.Wait()
    $stream = $task.Result
    try {
        $reader = [System.IO.WindowsRuntimeStreamExtensions]::AsStreamForRead($stream)
        $buffer = New-Object System.IO.MemoryStream
        try { $reader.CopyTo($buffer); [Console]::Out.Write([Convert]::ToBase64String($buffer.ToArray())) }
        finally { $buffer.Dispose(); $reader.Dispose() }
    } finally { $stream.Dispose() }
} finally { $synth.Dispose() }
'''


def synthesize_hebrew(text, *, runner=subprocess.run, platform=None):
    if (platform or sys.platform) != "win32":
        raise SpeechUnavailable("Windows Hebrew speech is unavailable on this platform")
    if not text.strip():
        return b""
    script = base64.b64encode(_SCRIPT.encode("utf-16-le")).decode("ascii")
    payload = base64.b64encode(text.encode("utf-8")).decode("ascii")
    try:
        result = runner(["powershell.exe", "-NoProfile", "-NonInteractive", "-EncodedCommand", script],
                        input=payload, text=True, capture_output=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise SpeechUnavailable("Hebrew speech synthesis could not start or timed out") from exc
    if result.returncode:
        raise SpeechUnavailable("Windows Hebrew voice could not synthesize speech")
    try:
        audio = base64.b64decode(result.stdout.strip(), validate=True)
    except (ValueError, TypeError) as exc:
        raise SpeechUnavailable("Windows speech returned invalid audio") from exc
    if not audio:
        raise SpeechUnavailable("Windows speech returned empty audio")
    return audio


def speak_hebrew_winrt(text, *, device=None):
    if not text.strip():
        return
    audio = synthesize_hebrew(text)
    try:
        import sounddevice
        import soundfile
        samples, rate = soundfile.read(io.BytesIO(audio), dtype="float32")
        try:
            sounddevice.play(samples, samplerate=rate, device=device, blocking=True)
        finally:
            sounddevice.stop()
    except Exception as exc:
        raise SpeechUnavailable("Could not play synthesized Hebrew speech") from exc
