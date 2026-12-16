"""Explicit one-time download. Run inside the dedicated environment."""
from pathlib import Path
import urllib.request
import hashlib
from huggingface_hub import snapshot_download
import speaker

snapshot_download("Systran/faster-whisper-small",
                  revision="536b0662742c02347bc0e980a01041f333bce120",
                  allow_patterns=["config.json", "model.bin", "tokenizer.json", "vocabulary.txt"],
                  local_dir="speech")
with Path("speech/model.bin").open("rb") as weights:
    if hashlib.file_digest(weights, "sha256").hexdigest() != "3e305921506d8872816023e4c273e75d2419fb89b24da97b4fe7bce14170d671":
        raise ValueError("Whisper checksum")
tmp = Path("speaker.part")
with urllib.request.urlopen(speaker.URL, timeout=120) as response:
    tmp.write_bytes(response.read())
if hashlib.sha256(tmp.read_bytes()).hexdigest() != speaker.SHA256:
    raise ValueError("speaker checksum")
tmp.replace(speaker.MODEL)
