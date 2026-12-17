"""Bounded read-only local DOCX summary. Never launch Office, macros or links."""
import json
import sys
import zipfile
import re
from collections import Counter
from xml.etree import ElementTree as ET


def summary(file):
    with zipfile.ZipFile(file) as z:
        with z.open("word/document.xml") as source:
            xml = source.read(8_000_001)
    if len(xml) > 8_000_000 or b"<!DOCTYPE" in xml:
        raise ValueError("Unsupported DOCX")
    root = ET.fromstring(xml)
    paragraphs = ["".join(t.text or "" for t in p.iterfind(".//{*}t")).strip()
                  for p in root.iterfind(".//{*}p")]
    lines = [p for p in paragraphs if p]
    if not lines:
        return "Hujjatda o‘qiladigan matn yo‘q."
    words = " ".join(lines).split()
    key = Counter(w.lower().strip(".,:;") for w in words if len(w) > 5)
    important = [p for p in lines if re.search(r"muddat|mas.ul|topshiriq|ta.minla|\d{2}[./-]\d{2}|срок|deadline", p, re.I)]
    return (f"{len(words)} so‘z · {len(lines)} paragraf\n{lines[0][:160]}\n"
            + "Ko‘p uchragan so‘zlar — " + ", ".join(w[:40] for w, _ in key.most_common(5))
            + ("\nMuddat va vazifalarga oid parchalar" if important else "\nDastlabki parchalar")
            + "".join("\n• " + p[:220] for p in (important or lines[1:])[:4]))


if __name__ == "__main__":
    print(json.dumps(summary(sys.argv[1])))
