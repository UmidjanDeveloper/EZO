"""Build-time offline smoke test, repeated from the installed application."""
import listen
import speaker
import sounddevice
import numpy as np
from faster_whisper import WhisperModel

speaker.verify()
audio = np.random.default_rng(42).normal(0, .03, 32000).astype(np.float32)
vector = speaker.embed(audio)
assert vector.shape == (256,) and np.isfinite(vector).all()
model = WhisperModel("speech", device="cpu", compute_type="int8", local_files_only=True)
segments, _ = model.transcribe(audio, language="uz", beam_size=1, vad_filter=True)
list(segments)
listen.recognize(model, audio)
assert sounddevice.get_portaudio_version()
print("Offline runtime, Uzbek decoder, VAD and speaker embedding loaded")

from document import summary
import io
import zipfile
testfile = io.BytesIO()
with zipfile.ZipFile(testfile, "w") as z:
    z.writestr("word/document.xml", '<w:document xmlns:w="urn:test"><w:p><w:r><w:t>Muddat 12.05.2026</w:t></w:r></w:p></w:document>')
assert "12.05.2026" in summary(testfile)

import tempfile
from pathlib import Path
from pypdf import PdfWriter
from messenger import qr_data
assert qr_data("tg://login?token=synthetic").startswith("data:image/png;base64,")
with tempfile.TemporaryDirectory() as folder:
    f = Path(folder)
    (f / "data.csv").write_text("Nomi,Summa\nA,20\nB,30\n")
    assert "jami 50" in summary(str(f / "data.csv"))
    (f / "data.txt").write_text("Mas'ul: Bek")
    assert "Bek" in summary(str(f / "data.txt"))
    pdf = PdfWriter()
    pdf.add_blank_page(width=120, height=100)
    pdf.write(str(f / "data.pdf"))
    assert "OCR" in summary(str(f / "data.pdf"))
    with zipfile.ZipFile(f / "data.xlsx", "w") as z:
        z.writestr("xl/worksheets/sheet1.xml", '<worksheet><row><c r="A1" t="inlineStr"><is><t>Jami</t></is></c></row><row><c r="A2"><v>45</v></c></row></worksheet>')
    assert "jami 45" in summary(str(f / "data.xlsx"))
