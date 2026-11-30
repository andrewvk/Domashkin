# -*- coding: utf-8 -*-
"""Конвертация учебника «История России. 6 класс» (Мединский, Торкунов), часть 2 курса,
PDF → markdown по параграфам + картинки + индекс. Без аудио и презентаций."""
import os
import re

import pymupdf

PDF = r"E:\Temp\Istoriya_Rossii_6_klass_Medinskiy.pdf"
OUT = r"C:\Users\avk\OneDrive\Teacher\textbooks\history6rus"
PICS = os.path.join(OUT, "pics")

CHAPTERS = {
    "I": "Великое переселение народов на территории современной России. Государство Русь",
    "II": "Русские земли в середине XII — начале XIII в.",
    "III": "Русские земли в середине XIII — XIV в.",
    "IV": "Создание единого Российского государства",
}

doc = pymupdf.open(PDF)

para_re = re.compile(r"^§\s*(\d+)(\s*[—–-]\s*(\d+))?([\s.]|$)")
chap_re = re.compile(r"^ГЛАВА\s+([IVX]+)", re.I)
junk_res = [
    re.compile(r"^\d{1,3}$"),           # номер страницы
    re.compile(r"^[Гг][Лл][Аа][Вв][Аа]\s+[IVX]+\.?$"),  # колонтитул/строка главы (любой регистр)
    re.compile(r"^§\s*\d+"),            # колонтитул/заголовок параграфа
    re.compile(r"^[\?●•\s]+$"),         # одиночные маркеры
]

PUA = {"\uf401": "", "\uf070": "□ "}  # \uf401 — пустой глиф-кернинг, \uf070 — иконка «вопрос к иллюстрации»


def fix(s):
    for k, v in PUA.items():
        s = s.replace(k, v)
    s = s.replace("\xa0", " ")
    return re.sub(r"\s{2,}", " ", s).strip()


def clean(lines):
    out = []
    for l in lines:
        l = fix(l)
        if not l:
            continue
        if any(r.match(l) for r in junk_res):
            continue
        out.append(l)
    return out


# --- 1) параграфы и главы -------------------------------------------------
sections = []  # [key, num_label, start_idx]
seen = set()
first_chapter_pages = {}
for i in range(doc.page_count):
    text = doc[i].get_text()
    m = re.search(r"^ГЛАВА\s+([IVX]+)", text, re.M | re.I)
    if m and m.group(1) not in first_chapter_pages:
        first_chapter_pages[m.group(1)] = i
    for line in text.splitlines():
        pm = para_re.match(line.strip())
        if pm:
            key = pm.group(1) + (f"-{pm.group(3)}" if pm.group(3) else "")
            if key not in seen:
                seen.add(key)
                num = (pm.group(1) + ("-" + pm.group(3) if pm.group(3) else "")).replace("—", "-").replace("–", "-")
                sections.append([key, num, i])
                break

for s in sections:
    best = None
    for rom, pg in first_chapter_pages.items():
        if pg <= s[2]:
            best = rom
    s.append(best or "I")

# --- 2) заголовки параграфов: берём самую длинную строку вида «§ N. ...» ----
titles = {}
for i in range(doc.page_count):
    for line in doc[i].get_text().splitlines():
        l = fix(line)
        m = re.match(r"^§\s*(\d+(?:\s*[—–-]\s*\d+)?)\.?\s+(.+)$", l)
        if m:
            num = re.sub(r"\s+", "", m.group(1)).replace("—", "-").replace("–", "-")
            t = m.group(2).strip()
            t = re.sub(r"(\s*\.){2,}\s*\d*\s*$", "", t).strip()  # точки-отточия + № стр. из оглавления
            t = re.sub(r"\s+\d{1,3}$", "", t).strip()
            if len(t) > 6 and (num not in titles or len(t) > len(titles[num])):
                titles[num] = t

CAP_FIX = {"европа": "Европа", "иван": "Иван", "игоре": "Игоре", "игоря": "Игоря",
           "новгородская": "Новгородская", "натиск": "Натиск", "начало": "Начало",
           "наследники": "Наследники"}


def cap_title(t):
    for w, W in CAP_FIX.items():
        t = re.sub(rf"(?<![\wА-ЯЁа-яё]){w}(?![\wА-ЯЁа-яё])", W, t)
    words = t.split()
    if words:
        words[0] = words[0][0].upper() + words[0][1:]
    return " ".join(words)


# --- 3) оглавление и приложения --------------------------------------------
toc_idx = None
for i in range(doc.page_count - 30, doc.page_count):
    head = re.sub(r"^\s*\d{1,3}\s*", "", doc[i].get_text()[:30])
    if re.match(r"^\s*ОГЛАВЛ", head, re.I):
        toc_idx = i
        break

backmatter = [
    ("Заключение", "zaklyuchenie"),
    ("Словарь понятий и терминов", "slovar"),
    ("Династия Рюриковичей", "dinastia"),
    ("Основные события истории России", "sobytiya"),
    ("исторические карты", "karty"),
]
bounds = {}
for title, slug in backmatter:
    for i in range(sections[-1][2], toc_idx or doc.page_count):
        flat = re.sub(r"\s+", " ", doc[i].get_text()).lower()
        if title.lower() in flat:
            bounds[slug] = (title, i)
            break

print("toc at", toc_idx, "| backmatter:", {k: v[1] + 1 for k, v in bounds.items()})

os.makedirs(OUT, exist_ok=True)
os.makedirs(PICS, exist_ok=True)

# --- 4) картинки: кластеры image-блоков страницы ----------------------------
def page_images(pno, full=False):
    """Список прямоугольников иллюстраций страницы (pt)."""
    page = doc[pno]
    if full:  # векторные карты в приложении — рендерим страницу целиком
        return [page.rect]
    rects = []
    for b in page.get_text("dict")["blocks"]:
        if b["type"] != 1:
            continue
        r = pymupdf.Rect(b["bbox"])
        if r.width < 95 or r.height < 95:      # мелкие фрагменты/иконки
            continue
        if r.y0 < 60 and r.height < 80:        # верхняя декоративная полоса
            continue
        rects.append(r)
    # поглощение вложенных/перекрывающихся
    kept = []
    for r in sorted(rects, key=lambda r: -abs(r)):
        if not any(r in k or (k & r).get_area() > 0.55 * abs(r) for k in kept):
            kept.append(r)
    return kept


def render_images(pno, page_rects):
    """Рендер кластеров в png, список markdown-строк."""
    out = []
    page = doc[pno]
    for k, r in enumerate(page_rects):
        fname = f"p{pno + 1:03d}_{chr(97 + k)}.png"
        pix = page.get_pixmap(matrix=pymupdf.Matrix(2, 2), clip=r)
        pix.save(os.path.join(PICS, fname))
        out.append(f"![иллюстрация, стр. {pno + 1}](pics/{fname})")
    return out


end_punct = re.compile(r"[.?!:;»]$")


def extract_blocks(start, end, full_pages=None):
    """Страницы [start, end] → список markdown-блоков (абзацы и картинки)."""
    full_pages = full_pages or set()
    blocks = []
    buf = ""
    for i in range(start, end + 1):
        page_paras = []
        for line in clean(doc[i].get_text().splitlines()):
            if len(line) <= 1 and not line.isdigit():
                continue
            if re.match(r"^[\*•\-–—\|]+$", line):
                continue
            if buf.endswith("-") or buf.endswith("\u00ad"):
                buf = buf.rstrip("\u00ad-") + line  # перенос слова
                continue
            buf = (buf + " " + line).strip() if buf else line
            if end_punct.search(buf) and len(buf) > 40:
                buf = buf.replace("\u00ad", "")
                page_paras.append(buf)
                buf = ""
        if buf:
            page_paras.append(buf)
            buf = ""
        blocks.extend(p for p in page_paras if p)
        blocks.extend(render_images(i, page_images(i, full=i in full_pages)))
    return blocks


def write_md(fname, header, meta, blocks):
    body = "\n\n".join(blocks).strip()
    with open(os.path.join(OUT, fname), "w", encoding="utf-8") as f:
        f.write(f"# {header}\n\n> {meta}\n\n{body}\n")


def slug_ru(s):
    s = re.sub(r"[§*?:\"<>|/\\]+", "", s).replace("—", "-").replace("–", "-")
    return re.sub(r"\s+", " ", s).strip()


# --- 5) введение ------------------------------------------------------------
intro_end = first_chapter_pages.get("I", sections[0][2])
write_md("00 - Введение.md", "Введение",
         "Учебник «История России. IX — начало XVI в.» (В. Р. Мединский, А. В. Торкунов), 6 кл. — Введение",
         extract_blocks(2, intro_end - 1))

# --- 6) параграфы -----------------------------------------------------------
index = {"chapters": {}, "paras": []}
last_end = bounds.get("zaklyuchenie", (None, toc_idx or doc.page_count))[1] - 1
for n, s in enumerate(sections):
    key, num, start, rom = s
    # первый параграф главы начинается со страницы-открытия главы
    if n > 0 and sections[n - 1][3] != rom and first_chapter_pages.get(rom) is not None:
        start = min(start, first_chapter_pages[rom])
    end = sections[n + 1][2] - 1 if n + 1 < len(sections) else last_end
    title = cap_title(titles.get(num, f"Параграф {num}"))
    chap_title = CHAPTERS.get(rom, rom or "")
    meta = f"§ {num} · Глава {rom}. {chap_title} · стр. PDF {start + 1}–{end + 1}"
    fname = f"{int(re.match(r'\d+', num).group()):02d} - {slug_ru(title)[:80]}.md"
    write_md(fname, f"§ {num}. {title}", meta, extract_blocks(start, end))
    index["chapters"].setdefault(rom or "?", {"title": chap_title, "paras": []})["paras"].append(
        {"num": num, "title": title, "file": fname}
    )
    print("OK", fname)

# --- 7) приложения -----------------------------------------------------------
BACK_TITLES = {"zaklyuchenie": "Заключение", "slovar": "Словарь понятий и терминов",
               "dinastia": "Династия Рюриковичей в IX — начале XVI в.",
               "sobytiya": "Основные события истории России IX — первой трети XVI в.",
               "karty": "Исторические карты"}
back_ranges = sorted([(v[1], k, v[0]) for k, v in bounds.items()])
for n, (start, slug, _) in enumerate(back_ranges):
    end = back_ranges[n + 1][0] - 1 if n + 1 < len(back_ranges) else (toc_idx or doc.page_count) - 1
    title = BACK_TITLES[slug]
    fname = f"z{slug}.md"
    write_md(fname, title, f"Учебник «История России», 6 кл. — {title}",
             extract_blocks(start, end, full_pages=set(range(start, end + 1)) if slug == "karty" else None))
    print("OK", fname)

# --- 8) тезисы для индекса ----------------------------------------------------
point_re = re.compile(r"(\d{1,2})\s+([А-ЯЁ][а-яё][^.?!]{4,70})\.")


def summarize(fname):
    t = open(os.path.join(OUT, fname), encoding="utf-8").read()
    q = ""
    for p in t.split("\n\n"):
        p = p.strip()
        if p.endswith("?") and len(p) < 250 and not p.startswith(">") and not p[0].isdigit():
            q = p
            break
    points = {}
    for m in point_re.finditer(t):
        n, title = int(m.group(1)), m.group(2).strip()
        if 1 <= n <= 8 and len(title.split()) >= 2 and n not in points:
            points[n] = title
    return q, [points[k] for k in sorted(points)][:6]


# --- 9) индекс -----------------------------------------------------------------
lines = ["# Индекс: История России. IX — начало XVI в., 6 класс (часть 2 курса)",
         "",
         "Источник: `E:\\Temp\\Istoriya_Rossii_6_klass_Medinskiy.pdf` (240 стр., В. Р. Мединский, А. В. Торкунов, «Просвещение», 2025). "
         "Конвертация: `skill-dev/scripts/convert_history6rus.py`.",
         "",
         "Тезисы помогают выбрать нужный параграф. Файл параграфа загружается целиком только при работе с ним.",
         ""]
for rom in ["I", "II", "III", "IV"]:
    ch = index["chapters"].get(rom)
    if not ch:
        continue
    lines.append(f"## Глава {rom}. {ch['title']}")
    lines.append("")
    for p in ch["paras"]:
        lines.append(f"- **§ {p['num']}. {p['title']}** → [{p['file']}]({p['file'].replace(' ', '%20')})")
        try:
            q, pts = summarize(p["file"])
        except OSError:
            q, pts = "", []
        if q:
            lines.append(f"  - Вопрос: {q}")
        for k, pt in enumerate(pts, 1):
            lines.append(f"  - {k}. {pt}")
    lines.append("")
lines.append("## Приложения")
lines.append("")
for _, slug, _ in back_ranges:
    lines.append(f"- {BACK_TITLES[slug]} → [z{slug}.md](z{slug}.md)")
lines.append("")
with open(os.path.join(OUT, "INDEX.md"), "w", encoding="utf-8") as f:
    f.write("\n".join(lines))
print("DONE INDEX")
