"""Find an already-downloaded faster-whisper model without network access."""
from pathlib import Path
import os


def find_local_model(cache_root=None):
    if cache_root is None:
        hf_home = Path(os.environ.get("HF_HOME", Path.home() / ".cache" / "huggingface"))
        cache_root = Path(os.environ.get("HF_HUB_CACHE", hf_home / "hub"))
    model_dir = Path(cache_root) / "models--Systran--faster-whisper-base"
    ref = model_dir / "refs" / "main"
    if ref.is_file():
        revision = ref.read_text(encoding="utf-8").strip()
        if not revision or Path(revision).name != revision or revision in (".", ".."):
            return None
        candidate = model_dir / "snapshots" / revision
        if (candidate / "model.bin").is_file() and (candidate / "config.json").is_file():
            return candidate
    snapshots = model_dir / "snapshots"
    if not snapshots.is_dir():
        return None
    candidates = [path for path in snapshots.iterdir() if path.is_dir()
                  and (path / "model.bin").is_file() and (path / "config.json").is_file()]
    return candidates[0] if len(candidates) == 1 else None
