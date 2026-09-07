# -*- coding: utf-8 -*-
"""Озвучка параграфа учебника истории 6 класса через edge-tts (голос Дмитрий).

Использование: python tts_history6.py <номер_параграфа> [например 10 или "11-12"]
Результат: textbooks/history6/audio/<имя параграфа>.mp3
"""
import re
import sys
import glob
import os
import subprocess

BASE = r"C:\Users\avk\OneDrive\Teacher\textbooks\history6"
AUDIO = os.path.join(BASE, "audio")
VOICE = "ru-RU-DmitryNeural"
RATE = "-12%"
TMP = r"C:\Users\avk\AppData\Local\Temp\opencode\tts_input.txt"


def main():
    if len(sys.argv) < 2:
        sys.exit("Укажите номер параграфа, например: python tts_history6.py 10")
    num = sys.argv[1].zfill(2)
    matches = glob.glob(os.path.join(BASE, f"{num} - *.md"))
    if not matches:
        sys.exit(f"Параграф {num} не найден в {BASE}")
    src = matches[0]

    t = open(src, encoding="utf-8").read()
    t = "\n".join(l for l in t.splitlines() if not l.startswith("#") and not l.startswith(">"))
    t = re.sub(r"[•\u00ad]", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    open(TMP, "w", encoding="utf-8").write(t)

    os.makedirs(AUDIO, exist_ok=True)
    dst = os.path.join(AUDIO, os.path.basename(src)[:-3] + ".mp3")
    subprocess.run(
        [sys.executable, "-m", "edge_tts", "--voice", VOICE, f"--rate={RATE}",
         "--file", TMP, "--write-media", dst],
        check=True,
    )
    print("OK:", dst, os.path.getsize(dst), "bytes")


if __name__ == "__main__":
    main()
