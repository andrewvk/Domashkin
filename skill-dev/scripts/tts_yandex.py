# -*- coding: utf-8 -*-
"""Озвучка параграфа учебника истории 6 кл. через Yandex SpeechKit.

Использование: python tts_yandex.py <номер_параграфа> [голос]
  голос по умолчанию: filipp (варианты: alena, madi, marina, philipp...)

Ключ API: %USERPROFILE%\\.config\\domashkin\\yandex_api.key
folder_id: %USERPROFILE%\\.config\\domashkin\\yandex_folder.id  ИЛИ перем. YC_FOLDER_ID
"""
import re
import sys
import glob
import os
import urllib.request
import urllib.parse

BASE = r"C:\Users\avk\OneDrive\Teacher\textbooks\history6"
AUDIO = os.path.join(BASE, "audio")
KEYFILE = os.path.join(os.environ["USERPROFILE"], ".config", "domashkin", "yandex_api.key")
FOLDERFILE = os.path.join(os.environ["USERPROFILE"], ".config", "domashkin", "yandex_folder.id")
URL = "https://tts.api.cloud.yandex.net/speech/v1/tts:synthesize"
CHUNK = 4500  # лимит API — 5000 символов, берём с запасом


def split_text(t):
    """Нарезать текст на куски <= CHUNK по границам предложений."""
    parts, buf = [], ""
    for sent in re.split(r"(?<=[.!?])\s+", t):
        if len(buf) + len(sent) + 1 <= CHUNK:
            buf = (buf + " " + sent).strip()
        else:
            if buf:
                parts.append(buf)
            buf = sent[:CHUNK]
    if buf:
        parts.append(buf)
    return parts


def synth_chunk(text, voice, key, folder):
    data = urllib.parse.urlencode({
        "text": text,
        "voice": voice,
        "folderId": folder,
        "format": "mp3",
        "lang": "ru-RU",
        "sampleRateHertz": "48000",
    }).encode()
    req = urllib.request.Request(URL, data=data, headers={"Authorization": f"Api-Key {key}"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read()


def main():
    if len(sys.argv) < 2:
        sys.exit("Укажите номер параграфа, например: python tts_yandex.py 1 [голос]")
    num = sys.argv[1].zfill(2)
    voice = sys.argv[2] if len(sys.argv) > 2 else "filipp"

    matches = glob.glob(os.path.join(BASE, f"{num} - *.md"))
    if not matches:
        sys.exit(f"Параграф {num} не найден")
    src = matches[0]

    key = open(KEYFILE, encoding="utf-8").read().strip()
    folder = os.environ.get("YC_FOLDER_ID") or (
        open(FOLDERFILE, encoding="utf-8").read().strip() if os.path.exists(FOLDERFILE) else ""
    )
    if not folder:
        sys.exit("Не задан folder_id: создайте файл " + FOLDERFILE + " или переменную YC_FOLDER_ID")

    t = open(src, encoding="utf-8").read()
    t = "\n".join(l for l in t.splitlines() if not l.startswith("#") and not l.startswith(">"))
    t = re.sub(r"[•\u00ad]", " ", t)
    t = re.sub(r"\s+", " ", t).strip()

    chunks = split_text(t)
    print(f"Параграф: {os.path.basename(src)}; {len(t)} символов, {len(chunks)} запросов, голос {voice}")

    os.makedirs(AUDIO, exist_ok=True)
    dst = os.path.join(AUDIO, os.path.basename(src)[:-3] + f" ({voice}).mp3")
    total = 0
    with open(dst, "wb") as f:
        for i, ch in enumerate(chunks, 1):
            print(f"  запрос {i}/{len(chunks)} ({len(ch)} симв.)...", end=" ")
            mp3 = synth_chunk(ch, voice, key, folder)
            f.write(mp3)
            total += len(mp3)
            print(f"{len(mp3)} байт")
    print("OK:", dst, total, "bytes")


if __name__ == "__main__":
    main()
