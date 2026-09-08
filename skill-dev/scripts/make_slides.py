# -*- coding: utf-8 -*-
"""Сборка PPTX-презентации по параграфу учебника истории с озвучкой Яндекса.

Использование: python make_slides.py <номер_параграфа>
  - слайды: титул + по слайду на смысловой пункт + итоги
  - аудио: отдельная озвучка текста КАЖДОГО слайда (рассинхрона нет)
  - иллюстрации: из страниц PDF, где идёт этот пункт
  - аудио запускается автоматически при открытии слайда
Требования: python-pptx, pymupdf, imageio-ffmpeg
"""
import re
import os
import sys
import glob
import hashlib
import tempfile

import pymupdf
import imageio_ffmpeg
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.oxml.ns import qn

from tts_yandex import synth_chunk, split_text, KEYFILE, FOLDERFILE

FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
BASE = r"C:\Users\avk\OneDrive\Teacher\textbooks\history6"
AUDIO = os.path.join(BASE, "audio")
OUT = os.path.join(BASE, "slides")
PDF = r"E:\Temp\history6.pdf"
VOICE = "filipp"

point_re = re.compile(r"(\d{1,2})\s+([А-ЯЁ][а-яё][^.?!]{2,70})[.?!]")
ctrl_re = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


def yandex_creds():
    key = open(KEYFILE, encoding="utf-8").read().strip()
    folder = os.environ.get("YC_FOLDER_ID") or open(FOLDERFILE, encoding="utf-8").read().strip()
    return key, folder


def synth_narration(text, dst, key, folder):
    """Озвучить текст слайда (с нарезкой по 5000 символов) в один mp3."""
    parts = split_text(text)
    with open(dst, "wb") as f:
        for ch in parts:
            f.write(synth_chunk(ch, VOICE, key, folder))
    return os.path.getsize(dst)


def load_paragraph(num):
    src = [f for f in glob.glob(os.path.join(BASE, "*.md"))
           if os.path.basename(f).startswith(num + " ")][0]
    raw = open(src, encoding="utf-8").read()
    pstart, pend = 0, 0
    m = re.search(r"стр\.\s*PDF\s*(\d+)[–-](\d+)", raw)
    if m:
        pstart, pend = int(m.group(1)) - 1, int(m.group(2)) - 1
    t = "\n".join(l for l in raw.splitlines() if not l.startswith("#") and not l.startswith(">"))
    t = ctrl_re.sub("", t)
    t = re.sub(r"[•\u00ad]", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    return os.path.basename(src), t, pstart, pend


def norm(s):
    return re.sub(r"\s+", "", s.lower())


def extract_images(doc, pstart, pend, outdir):
    """[(png_path, caption, page_no)] по страницам параграфа."""
    results, seen_bytes, seen_areas = [], set(), []
    for pno in range(pstart, min(pend + 1, doc.page_count)):
        page = doc[pno]
        d = page.get_text("dict")
        text_blocks = [b for b in d["blocks"] if b["type"] == 0]
        for b in d["blocks"]:
            if b["type"] != 1 or not b.get("image"):
                continue
            ibox = pymupdf.Rect(b["bbox"])
            if ibox.width < 70 or ibox.height < 100:
                continue  # декоративные полосы и иконки
            k = hashlib.md5(b["image"]).hexdigest()
            if k in seen_bytes:
                continue
            # дубли: одна картинка двумя блоками на одной странице (почти equal area)
            if any(p == pno and abs(a - ibox.get_area()) / max(a, ibox.get_area()) < 0.2
                   for p, a in seen_areas):
                continue
            seen_bytes.add(k)
            seen_areas.append((pno, ibox.get_area()))
            try:  # рендерим область страницы: маски/цвета гарантированно как в учебнике
                pix = page.get_pixmap(matrix=pymupdf.Matrix(2, 2), clip=ibox)
                f = os.path.join(outdir, f"img_p{pno}_{len(results):02d}.png")
                pix.save(f)
                if os.path.getsize(f) < 2000:
                    os.remove(f)
                    continue
            except Exception:
                continue
            cap = ""
            for tb in text_blocks:
                tbox = pymupdf.Rect(tb["bbox"])
                txt = " ".join(s["text"] for ln in tb["lines"] for s in ln["spans"]).strip()
                overlap = min(ibox.x1, tbox.x1) - max(ibox.x0, tbox.x0)
                if (0 < tbox.y0 - ibox.y1 < 45 and overlap > ibox.width * 0.3
                        and 5 < len(txt) < 200
                        and ".indd" not in txt and not txt.startswith("S ")):
                    cap = ctrl_re.sub("", txt).strip()
                    break
            results.append((f, cap, pno, ibox.get_area()))
    return results


def split_points(t, doc, pstart):
    """Пункты + диапазон страниц каждого (по поиску начала текста пункта в PDF)."""
    marks, seen = [], set()
    for m in point_re.finditer(t):
        n = int(m.group(1))
        if 1 <= n <= 8 and n not in seen:
            seen.add(n)
            marks.append((n, m.start(), m.end(), m.group(2).strip()))
    if not marks:
        return t, []
    # страница начала каждого пункта: ищем заголовок пункта в тексте страниц
    page_texts = {p: norm(doc[p].get_text()) for p in range(pstart, min(pstart + 20, doc.page_count))}
    starts = []
    for n, s, e, title in marks:
        needle = norm(title)[:40]
        pg = None
        for p, pt in page_texts.items():
            if needle and needle in pt:
                pg = p
                break
        starts.append(pg)
    intro = t[: marks[0][1]]
    points = []
    for i, (n, s, e, title) in enumerate(marks):
        end = marks[i + 1][1] if i + 1 < len(marks) else len(t)
        pg0 = starts[i] if starts[i] is not None else pstart
        pg1 = starts[i + 1] if i + 1 < len(starts) and starts[i + 1] is not None else pg0 + 2
        points.append((n, title, t[e:end].strip(), pg0, max(pg0, pg1 - 1)))
    return intro, points


def norm_cap(s):
    return re.sub(r"\s+", " ", ctrl_re.sub("", s)).strip().lower()


def strip_captions(text, captions):
    """Удалить предложения-подписи из текста (по нормализованному совпадению)."""
    caps = {norm_cap(c) for c in captions if c and len(c) > 10}
    if not caps:
        return text
    kept = []
    for s in re.split(r"(?<=[.!?])\s+", text):
        if norm_cap(s) in caps:
            continue
        kept.append(s)
    return " ".join(kept)


def is_captionish(s):
    hints = ("худож", "миниатюр", "мозаик", "фотограф", "реконструкц", "рисунок",
             "гравюр", "фреск", "портрет", "современн")
    return len(s) < 160 and any(h in s.lower() for h in hints)


def bullets(text, max_bullets=4):
    out = []
    for s in re.split(r"(?<=[.!?])\s+", text):
        if len(s) > 15 and not s.startswith("S ") and not s[0].isdigit() and not is_captionish(s):
            out.append(s if len(s) < 160 else s[:157] + "…")
        if len(out) >= max_bullets:
            break
    return out or ["(см. учебник)"]


def autoplay(slide):
    """Аудио на слайде стартует автоматически (delay indefinite -> 0)."""
    timing = slide._element.find(qn("p:timing"))
    if timing is None:
        return
    for cond in timing.iter(qn("p:cond")):
        if cond.get("delay") == "indefinite":
            cond.set("delay", "0")


def build_slide(prs, blank, head, blts, images=()):
    """images: [(path, caption), ...] — до 3, в правой колонке."""
    slide = prs.slides.add_slide(blank)
    tb = slide.shapes.add_textbox(Inches(0.5), Inches(0.4), Inches(12.3), Inches(1.3))
    p = tb.text_frame.paragraphs[0]
    p.text = ctrl_re.sub("", head)
    p.runs[0].font.size = Pt(32)
    p.runs[0].font.bold = True

    images = [im for im in images if im[0] and os.path.exists(im[0])][:3]
    text_w = 7.2 if images else 12.2
    tb2 = slide.shapes.add_textbox(Inches(0.7), Inches(1.9), Inches(text_w), Inches(5.0))
    tf = tb2.text_frame
    tf.word_wrap = True
    for j, b in enumerate(blts):
        par = tf.paragraphs[0] if j == 0 else tf.add_paragraph()
        par.text = "• " + ctrl_re.sub("", b)
        par.runs[0].font.size = Pt(19)
        par.space_after = Pt(12)

    if images:
        n = len(images)
        col_top, col_h = Inches(1.8), Inches(5.3)
        slot = int(col_h / n)
        for k, (img, cap) in enumerate(images):
            top = col_top + k * slot
            img_h = slot - Inches(0.9 if cap else 0.2)
            try:
                pic = slide.shapes.add_picture(img, Inches(8.3), top, height=img_h)
                if pic.width > Inches(4.5):
                    ratio = Inches(4.5) / pic.width
                    pic.width = int(pic.width * ratio)
                    pic.height = int(pic.height * ratio)
                    pic.left = int(Inches(8.3) + (Inches(4.5) - pic.width) / 2)
                if cap:
                    cb = slide.shapes.add_textbox(Inches(8.3), top + img_h, Inches(4.5), Inches(0.8))
                    cpf = cb.text_frame
                    cpf.word_wrap = True
                    cp = cpf.paragraphs[0]
                    cp.text = ctrl_re.sub("", cap)
                    cp.runs[0].font.size = Pt(11)
                    cp.runs[0].font.italic = True
            except Exception as e:
                print("  ! картинка:", e)
    return slide


def main():
    num = sys.argv[1].zfill(2) if len(sys.argv) > 1 else "01"
    title, text, pstart, pend = load_paragraph(num)
    if pstart <= 0:
        sys.exit("В md нет меты со страницами PDF — прогоните convert_history6.py")
    key, folder = yandex_creds()
    doc = pymupdf.open(PDF)

    tmpdir = tempfile.mkdtemp(prefix="slides_")
    imgs = extract_images(doc, pstart, pend, tmpdir)
    # вырезаем подписи к иллюстрациям из текста (не читаем их голосом и в тезисах)
    text = strip_captions(text, [c[1] for c in imgs])
    intro, points = split_points(text, doc, pstart)
    if not points:
        sys.exit("Не удалось разбить параграф на пункты")

    # саммари (если составлены вручную): summaries/<num>.json
    import json
    sfile = os.path.join(OUT, "summaries", num + ".json")
    summaries = {}
    if os.path.exists(sfile):
        summaries = json.load(open(sfile, encoding="utf-8"))
        print("саммари:", sfile)

    # слайды: (заголовок, текст для озвучки, тезисы, диапазон страниц)
    slides = [(title, intro, summaries.get("intro") or bullets(intro, 3), (pstart, pstart))]
    for n, ptitle, ptext, pg0, pg1 in points:
        blts = summaries.get(str(n)) or bullets(ptext)
        slides.append((f"{n}. {ptitle}", f"{ptitle}. {ptext}", blts, (pg0, pg1)))
    slides.append(("Подведём итоги", "", [
        "Главные мысли параграфа — перескажи своими словами",
        "Ответь на вопросы после параграфа в учебнике"], (pend, pend)))

    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]

    used = set()
    for i, (head, body, blts, (pg0, pg1)) in enumerate(slides):
        # до трёх самых больших картинок со страниц этого пункта (или соседних)
        images = []
        if i > 0:
            for pad in (0, 1, 99):  # свои страницы -> ±1 -> любые свободные
                cand = [(j, c) for j, c in enumerate(imgs)
                        if j not in used and pg0 - pad <= c[2] <= pg1 + pad]
                if cand:
                    cand.sort(key=lambda jc: -jc[1][3])
                    for j, c in cand[:3]:
                        used.add(j)
                        images.append((c[0], c[1]))
                    break
        slide = build_slide(prs, blank, head, blts, images)

        if len(body) > 80:
            cache = os.path.join(OUT, "_cache")
            os.makedirs(cache, exist_ok=True)
            seg = os.path.join(cache, f"{VOICE}_{hashlib.md5(body.encode()).hexdigest()[:12]}.mp3")
            if not os.path.exists(seg):
                synth_narration(body, seg, key, folder)
            with open(seg, "rb") as af:
                slide.shapes.add_movie(af, Inches(12.2), Inches(6.7), Inches(0.7), Inches(0.7),
                                       mime_type="audio/mpeg")
            autoplay(slide)
        print(f"слайд {i + 1}: {head[:48]}..." + (f" + {len(images)} карт." if images else ""))

    import time
    dst = os.path.join(OUT, title[:-3] + ".pptx")
    for attempt in range(5):
        try:
            prs.save(dst)
            break
        except PermissionError:
            suffix = f" ({time.strftime('%H%M%S')})" if attempt else " (v3)"
            dst = os.path.join(OUT, title[:-3] + f"{suffix}.pptx")
    print("OK:", dst, os.path.getsize(dst), "bytes")


if __name__ == "__main__":
    main()
