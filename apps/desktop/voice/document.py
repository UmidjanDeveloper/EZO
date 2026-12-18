"""Read-only local document analysis. Never run macros, formulas or external links."""
import csv
import io
import json
import re
import sys
import zipfile
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree as ET


def xml_part(z, name):
    with z.open(name) as source:
        xml = source.read(8_000_001)
    if len(xml) > 8_000_000 or b"<!DOCTYPE" in xml:
        raise ValueError("Unsupported document")
    return ET.fromstring(xml)


def paragraphs(file):
    with zipfile.ZipFile(file) as z:
        root = xml_part(z, "word/document.xml")
    return ["".join(t.text or "" for t in p.iterfind(".//{*}t")).strip()
            for p in root.iterfind(".//{*}p")]


def sheet(file):
    with zipfile.ZipFile(file) as z:
        shared = []
        if "xl/sharedStrings.xml" in z.namelist():
            shared = ["".join(x.itertext()) for x in xml_part(z, "xl/sharedStrings.xml")]
        name = next(n for n in z.namelist() if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", n))
        for row in xml_part(z, name).iterfind(".//{*}row"):
            values = {}
            for c in row.iterfind("{*}c"):
                col = 0
                for ch in re.match("[A-Z]*", c.get("r", "")).group()[:3]:
                    col = col * 26 + ord(ch) - 64
                if not 1 <= col <= 50:
                    continue
                v = c.findtext("{*}v") or ""
                if c.get("t") == "s" and v.isdigit():
                    v = shared[int(v)]
                elif c.get("t") == "inlineStr":
                    v = "".join(n.text or "" for n in c.iterfind(".//{*}t"))
                values[col] = v[:256]
            if values:
                yield [values.get(i, "") for i in range(1, max(values)+1)]


def table(rows):
    from decimal import Decimal
    import itertools
    rows = iter(rows)
    headers = next(rows, [])[:50]
    if not headers:
        return "Jadval bo‘sh."
    sums = [Decimal(0)] * len(headers)
    counts = [0] * len(headers)
    n = 0
    for row in itertools.islice(rows, 10000):
        n += 1
        for i, cell in enumerate(row[:len(headers)]):
            number = cell.strip().replace(" ", "")
            if re.fullmatch(r"-?\d{1,16}(?:[.,]\d{1,8})?", number):
                sums[i] += Decimal(number.replace(",", "."))
                counts[i] += 1
    partial = next(rows, None) is not None
    return (f"{n} qator · {len(headers)} ustun · 1-qator sarlavha" +
            (" · faqat dastlabki 10 000 qator" if partial else "") +
            "\nSonli qiymatlar (formulalar qayta hisoblanmadi)\n" +
            "\n".join(f"{str(h)[:45] or i+1} — {counts[i]} ta, jami {sums[i]}" if counts[i]
                      else str(h)[:45] for i, h in enumerate(headers[:12])))


def summary(file):
    if isinstance(file, str):
        if Path(file).stat().st_size > 25_000_000:
            raise ValueError("Too large")
        ext = Path(file).suffix.lower()
    else:
        ext = ".docx"
    note = ""
    if ext == ".xlsx":
        return "Birinchi varaq · 50 ustungacha\n" + table(sheet(file))
    if ext in (".csv", ".txt"):
        with open(file, "rb") as f:
            data = f.read(4_000_001)
        if len(data) > 4_000_000:
            raise ValueError("Too large")
        content = data.decode("utf-8-sig")
        if ext == ".csv":
            dialect = csv.Sniffer().sniff(content[:4096], delimiters=",;\t")
            return table(csv.reader(io.StringIO(content), dialect))
        lines = content.splitlines()
    elif ext == ".pdf":
        from pypdf import PdfReader
        pdf = PdfReader(file)
        note = f"{len(pdf.pages)} sahifa · dastlabki {min(30,len(pdf.pages))} sahifa\n"
        lines = []
        for page in pdf.pages[:30]:
            lines.extend((page.extract_text() or "")[:50000].splitlines())
    else:
        lines = paragraphs(file)
    lines = [p.strip() for p in lines if p.strip()]
    if not lines:
        return "O‘qiladigan matn yo‘q. Skanerlangan hujjat uchun OCR kerak."
    words = " ".join(lines).split()
    key = Counter(w.lower().strip(".,:;") for w in words if len(w) > 5)
    important = [p for p in lines if re.search(r"muddat|mas.ul|topshiriq|ta.minla|\d{2}[./-]\d{2}|срок|deadline", p, re.I)]
    return (note + f"{len(words)} so‘z · {len(lines)} satr\n{lines[0][:160]}\n"
            + "Ko‘p uchragan so‘zlar — " + ", ".join(w[:40] for w, _ in key.most_common(5))
            + ("\nMuddat va vazifalarga oid parchalar" if important else "\nDastlabki parchalar")
            + "".join("\n• " + p[:220] for p in (important or lines[1:])[:4]))


if __name__ == "__main__":
    print(json.dumps(summary(sys.argv[1])))
