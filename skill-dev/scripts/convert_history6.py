# -*- coding: utf-8 -*-
"""Конвертация учебника истории 6 класса (PDF) в markdown по параграфам + индекс."""
import re
import pymupdf
import pymupdf4llm

PDF = r"E:\Temp\history6.pdf"
OUT = r"C:\Users\avk\OneDrive\Teacher\textbooks\history6"

CHAPTERS = {
    "I": "Европа в раннее Средневековье",
    "II": "Мусульманская цивилизация в VII—XI вв.",
    "III": "Средневековое европейское общество",
    "IV": "Расцвет Средневековья в Западной Европе",
    "V": "Страны и народы Азии, Африки и Америки в Средние века",
    "VI": "Осень Средневековья",
}

doc = pymupdf.open(PDF)

para_re = re.compile(r"^§\s*(\d+)(\s*[—–-]\s*\d+)?[\s.]")
chap_re = re.compile(r"^ГЛАВА\s+([IVX]+)")
junk_res = [
    re.compile(r"^\d{1,3}$"),                                    # номер страницы
    re.compile(r"^ГЛАВА\s+[IVX]+"),                              # колонтитул
    re.compile(r"^§\s*\d+"),                                     # колонтитул параграфа
    re.compile(r"^\d{4}-\d{2,5}.*\.indd"),
    re.compile(r"^\d{2}\.\d{2}\.\d{4}"),
    re.compile(r"^\d{2}:\d{2}:\d{2}"),
]

def clean(lines):
    out = []
    for l in lines:
        l = l.strip()
        if not l:
            continue
        if any(r.match(l) for r in junk_res):
            continue
        out.append(l)
    return out

# 1) находим первые вхождения параграфов и глав
sections = []  # (key, num_label, start_idx)
cur_chapter = None
first_chapter_pages = {}
seen = set()
for i in range(doc.page_count):
    text = doc[i].get_text()
    # глава: первое вхождение до параграфов на странице
    m = re.search(r"^ГЛАВА\s+([IVX]+)", text, re.M)
    if m and m.group(1) not in first_chapter_pages:
        first_chapter_pages[m.group(1)] = i
    for line in text.splitlines():
        line = line.strip()
        pm = para_re.match(line)
        if pm:
            key = pm.group(1) + (("-" + pm.group(2).replace(" ", "").lstrip("—–-")) if pm.group(2) else "")
            if key not in seen:
                seen.add(key)
                num = re.sub(r"\s+", "", pm.group(1) + (pm.group(2) or "")).replace("—", "-").replace("–", "-")
                sections.append([key, num, i])
                break  # один параграф-старт на страницу

# 2) сопоставляем параграфы с главами
for s in sections:
    best = None
    for rom, pg in first_chapter_pages.items():
        if pg <= s[2]:
            best = rom  # идём в порядке глав, остаётся последняя подходящая
    s.append(best or "I")

print("sections:", [(s[0], s[2], s[3] if len(s) > 3 else "?") for s in sections])

# 3) дополнительные (не-§) разделы: введение и приложения
backmatter = [
    ("Готовимся к аттестации", "attestacia"),
    ("Заключение", "zaklyuchenie"),
    ("Словарь понятий и терминов", "slovar"),
    ("Основные события истории Средних веков", "sobytiya"),
    ("Интернет-ресурсы", "internet"),
]
last_para_end = (sections[-1][2] - 1) if False else None
# конец последнего параграфа = страница перед первым backmatter/оглавлением
toc_idx = None
for i in range(213, doc.page_count):
    if "Оглавление" in doc[i].get_text()[:200]:
        toc_idx = i
        break

bounds = {}
for title, slug in backmatter:
    for i in range(sections[-1][2], toc_idx or doc.page_count):
        if title in re.sub(r"\s+", " ", doc[i].get_text()):
            bounds[slug] = (title, i)
            break

print("backmatter:", bounds, "toc at", toc_idx)

import os
os.makedirs(OUT, exist_ok=True)

def slug_ru(s):
    s = re.sub(r"[§*?:\"<>|/\\]+", "", s).replace("—", "-").replace("–", "-")
    return re.sub(r"\s+", " ", s).strip()

end_punct = re.compile(r"[.?!:;»]$")

def extract_pages(start, end):
    """Извлечь страницы [start, end], склеить строки в абзацы."""
    paras = []
    buf = ""
    for i in range(start, end + 1):
        for line in clean(doc[i].get_text().splitlines()):
            # одиночные символы — вертикальные надписи/мусор
            if len(line) <= 1 and not line.isdigit():
                continue
            if re.match(r"^[\*\•\-–—\|]+$", line):
                continue
            if buf.endswith("-"):
                buf = buf[:-1] + line  # перенос слова
                continue
            buf = (buf + " " + line).strip() if buf else line
            if end_punct.search(buf) and len(buf) > 40:
                buf = re.sub(r"[0-9A-F]{4}\s+\d{2,5}-[\d-]+_om5\.indd\s*\d*", "", buf)
                buf = buf.replace("\u00ad ", "").replace("\u00ad", "")
                buf = re.sub(r"\s{2,}", " ", buf).strip()
                if buf:
                    paras.append(buf)
                buf = ""
    if buf:
        paras.append(buf)
    return paras

def write_md(fname, header, meta, pages_text):
    body = "\n\n".join(pages_text).strip()
    with open(os.path.join(OUT, fname), "w", encoding="utf-8") as f:
        f.write(f"# {header}\n\n> {meta}\n\n{body}\n")

# 4) введение: страницы до первой главы
intro_end = first_chapter_pages.get("I", sections[0][2])
pages = extract_pages(0, intro_end - 1)
write_md("00 - Введение.md", "Введение", "Учебник «Всеобщая история. История Средних веков», 6 кл. — Введение", pages)

# 5) параграфы
index = {"chapters": {}, "paras": []}
for n, s in enumerate(sections):
    key, num, start = s[0], s[1], s[2]
    rom = s[3]
    end = sections[n + 1][2] - 1 if n + 1 < len(sections) else (bounds.get("attestacia", (None, toc_idx or doc.page_count))[1] - 1)
    # титул параграфа: строка(и) после "§ N" на стартовой странице (без чистки колонтитулов)
    raw = [l.strip() for l in doc[start].get_text().splitlines() if l.strip() and not re.match(r"^\d{1,3}$", l.strip())]
    title = ""
    for j, l in enumerate(raw):
        if para_re.match(l):
            rest = re.sub(r"^§\s*\d+\s*[–—-]?\s*\d*[\s.]*", "", l).strip()
            nxt = raw[j + 1] if j + 1 < len(raw) else ""
            nxt2 = raw[j + 2] if j + 2 < len(raw) else ""
            cand = rest or (nxt if not para_re.match(nxt) and len(nxt) > 8 else "")
            # если титул на следующей строке
            if not cand and nxt:
                cand = nxt
            title = cand
            break
    if not title:
        title = f"Параграф {num}"
    title = re.sub(r"\s+", " ", title)
    md = extract_pages(start, end)
    chap_title = CHAPTERS.get(rom, rom or "")
    meta = f"§ {num} · {('Глава ' + rom + '. ' + chap_title) if rom else ''} · стр. PDF {start + 1}–{end + 1}"
    fname = f"{int(re.match(r'\d+', num).group()):02d} - {slug_ru(title)[:80]}.md"
    write_md(fname, f"§ {num}. {title}", meta, md)
    index["chapters"].setdefault(rom or "?", {"title": chap_title, "paras": []})["paras"].append(
        {"num": num, "title": title, "file": fname}
    )
    print("OK", fname)

# 6) задняя часть
back_ranges = sorted([(v[1], k, v[0]) for k, v in bounds.items()])
for n, (start, slug, title) in enumerate(back_ranges):
    end = back_ranges[n + 1][0] - 1 if n + 1 < len(back_ranges) else (toc_idx or doc.page_count) - 1
    md = extract_pages(start, end)
    fname = f"z{slug}.md"
    write_md(fname, title, f"Учебник истории 6 кл. — {title}", md)
    print("OK", fname)

# 7) тезисы для индекса: вопрос параграфа + названия смысловых пунктов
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

# 8) индекс
lines = ["# Индекс: Всеобщая история. История Средних веков, 6 класс",
         "",
         "Источник: `E:\\Temp\\history6.pdf` (253 стр.). Конвертация: `skill-dev/scripts/convert_history6.py`.",
         "",
         "Тезисы помогают выбрать нужный параграф. Файл параграфа загружается целиком только при работе с ним.",
         ""]
order = ["I", "II", "III", "IV", "V", "VI"]
for rom in order:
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
for _, slug, title in back_ranges:
    lines.append(f"- {title} → [z{slug}.md](z{slug}.md)")
lines.append("")
with open(os.path.join(OUT, "INDEX.md"), "w", encoding="utf-8") as f:
    f.write("\n".join(lines))
print("DONE INDEX")
