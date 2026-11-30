# -*- coding: utf-8 -*-
"""Конвертация учебника биологии 6 класса (Пасечик, PDF) в markdown по параграфам + индекс.

Использует встроенное оглавление PDF (get_toc): страницы в TOC = физические страницы PDF.
"""
import os
import re
import pymupdf

PDF = r"E:\Temp\1740049236__6_klass_pasechnik_v_v_2023_.pdf"
OUT = r"C:\Users\avk\OneDrive\Teacher\textbooks\biology6"

doc = pymupdf.open(PDF)
toc = doc.get_toc()  # [level, title, page]

# --- разбор TOC на главы / параграфы / приложения -------------------------
paras = []        # (num, title, page0)
chapters = []     # (rom_num, title, page0)
backmatter = []   # (title, page0)

BACK_TITLES = {"Справочная информация": "spravka",
               "Словарь терминов": "slovar",
               "Предметный указатель": "ukazatel"}

for level, title, page in toc:
    p0 = page - 1
    t = re.sub(r"\s+", " ", title).strip()
    if level == 1 and t.startswith("Глава"):
        m = re.match(r"Глава\s+(\d+)", t)
        chapters.append((int(m.group(1)), re.sub(r"^Глава\s+\d+\.\s*", "", t), p0))
    elif level == 2:
        m = re.match(r"§\s*(\d+)\.\s*(.+)$", t)
        if m:
            paras.append([int(m.group(1)), m.group(2).strip(), p0])
        elif t.lower().startswith("введение"):
            paras.append([0, re.sub(r"^Введение\.\s*", "", t, flags=re.I).strip(), p0])
    elif level == 1 and t in BACK_TITLES:
        backmatter.append((t, BACK_TITLES[t], p0))

print("chapters:", chapters)
print("paras:", [(p[0], p[2]) for p in paras])
print("backmatter:", backmatter)

# конец каждого параграфа = начало следующего элемента TOC - 1
all_bounds = sorted([p[2] for p in paras] + [c[2] for c in chapters] + [b[2] for b in backmatter] + [doc.page_count])

def end_page(start0):
    for b in all_bounds:
        if b > start0:
            return b - 1
    return doc.page_count - 1

# --- очистка --------------------------------------------------------------
junk_res = [
    re.compile(r"^\d{1,3}$"),                 # номер страницы
    re.compile(r"^Глава\s+\d+"),              # колонтитул
    re.compile(r"^§\s*\d+"),                  # колонтитул
    re.compile(r"^ВВЕДЕНИЕ"),
]

def is_caps_heading(line):
    """ЗАГОЛОВОК ВНУТРИ ПАРАГРАФА (caps, до ~80 симв.)"""
    letters = [c for c in line if c.isalpha()]
    if not letters or len(line) > 90:
        return False
    return all(c.isupper() for c in letters)

def extract_pages(start, end):
    """Извлечь страницы [start, end], склеить строки в абзацы, caps-подзаголовки оставить отдельно."""
    out = []
    buf = ""
    def flush():
        nonlocal buf
        buf = re.sub(r"\s{2,}", " ", buf).strip()
        if buf:
            out.append(buf)
        buf = ""
    for i in range(start, end + 1):
        for line in doc[i].get_text().splitlines():
            l = line.strip()
            if not l or any(r.match(l) for r in junk_res):
                continue
            if len(l) <= 1:
                continue
            if is_caps_heading(l):
                flush()
                out.append("**" + l.rstrip(".") + "**")
                continue
            if buf.endswith("-"):
                buf = buf[:-1] + l  # перенос слова
                continue
            buf = (buf + " " + l).strip() if buf else l
            if re.search(r"[.?!:;»]$", buf) and len(buf) > 40:
                flush()
    flush()
    return out

def write_md(fname, header, meta, pages_text):
    with open(os.path.join(OUT, fname), "w", encoding="utf-8") as f:
        f.write(f"# {header}\n\n> {meta}\n\n" + "\n\n".join(pages_text).strip() + "\n")

def slug_ru(s):
    s = re.sub(r"[§*?:\"<>|/\\]+", "", s).replace("—", "-").replace("–", "-")
    return re.sub(r"\s+", " ", s).strip()

os.makedirs(OUT, exist_ok=True)

def chapter_for(page0):
    best = None
    for num, title, cp in chapters:
        if cp <= page0:
            best = (num, title)
    return best

# --- параграфы ------------------------------------------------------------
index = {"chapters": {}, "paras": []}
for num, title, start in paras:
    end = end_page(start)
    ch = chapter_for(start)
    ch_label = f"Глава {ch[0]}. {ch[1]}" if ch else ""
    meta = (f"{'§ ' + str(num) if num else 'Введение'} · {ch_label} · стр. PDF {start + 1}–{end + 1}")
    fname = f"{num:02d} - {slug_ru(title)[:80]}.md"
    header = f"§ {num}. {title}" if num else f"Введение. {title}"
    write_md(fname, header, meta, extract_pages(start, end))
    index["paras"].append({"num": num, "title": title, "file": fname, "chapter": ch})
    if ch:
        index["chapters"].setdefault(ch[0], {"title": ch[1], "paras": []})["paras"].append(
            {"num": num, "title": title, "file": fname})
    print("OK", fname)

# --- приложения -----------------------------------------------------------
for n, (title, slug, start) in enumerate(backmatter):
    end = end_page(start)
    write_md(f"z{slug}.md", title, f"Учебник биологии 6 кл. — {title}", extract_pages(start, end))
    print("OK", f"z{slug}.md")

# --- тезисы для индекса: caps-подзаголовки параграфа ----------------------
SERVICE = {"ВСПОМНИТЕ", "ПРОВЕРЬТЕ СЕБЯ", "ПОДУМАЙТЕ!", "ВЫПОЛНИТЕ ЗАДАНИЕ",
           "ШАГИ К УСПЕХУ", "ИССЛЕДУЙТЕ", "ЭТО ИНТЕРЕСНО", "ЗАПОМНИТЕ",
           "ВОПРОСЫ И ЗАДАНИЯ", "НОВЫЕ ПОНЯТИЯ", "МОЯ ЛАБОРАТОРИЯ",
           "ИЗ ИСТОРИИ НАУКИ", "ПРАКТИЧЕСКАЯ РАБОТА", "ЛАБОРАТОРНАЯ РАБОТА"}

def summarize(fname, limit=6, title=""):
    t = open(os.path.join(OUT, fname), encoding="utf-8").read()
    tw = set(re.sub(r"[^а-яёa-z ]", " ", title.lower()).split())
    subs = []
    for m in re.finditer(r"\*\*([^*]+)\*\*", t):
        s = m.group(1).strip()
        if s.upper() != s:
            continue
        SERVICE_SUB = ("ВОПРОС", "НОВЫЕ ПОНЯТИЯ", "ЛЮБОЗНАТЕЛЬН", "ВЫПОЛНИТЕ ЗАДАН",
                       "ЗНАЕТЕ ЛИ ВЫ", "ПОД МИКРОСКОПОМ", "ШАГИ К УСПЕХУ")
        if s in SERVICE or any(x in s for x in SERVICE_SUB):
            continue
        # отбрасываем обрывки: заканчиваются запятой/дефисом или короче 6 букв
        if len(s) < 6 or s.endswith(",") or s.endswith("-"):
            continue
        # первый символ — заглавная буква (не кавычка, не строчная)
        if not re.match(r"^[А-ЯЁA-Z]", s):
            continue
        if len(s.split()) < 2:
            continue
        # обрывки названия параграфа: все слова уже есть в титульнике
        if tw and all(w.lower() in tw for w in s.split() if len(w) > 3):
            continue
        if s not in subs:
            subs.append(s.capitalize() if s.isupper() else s)
    return subs[:limit]

# --- индекс ---------------------------------------------------------------
lines = ["# Индекс: Биология. Бактерии. Грибы. Растения, 6 класс (Пасечник В.В., 2023)",
         "",
         "Источник: `E:\\Temp\\1740049236__6_klass_pasechnik_v_v_2023_.pdf` (162 стр., текстовый слой). "
         "Конвертация: `skill-dev/scripts/convert_biology6.py`.",
         "",
         "Тезисы (подзаголовки параграфа) помогают выбрать нужный параграф. "
         "Файл параграфа загружается целиком только при работе с ним.",
         ""]
for chnum in sorted(index["chapters"]):
    ch = index["chapters"][chnum]
    lines.append(f"## Глава {chnum}. {ch['title']}")
    lines.append("")
    for p in ch["paras"]:
        label = f"§ {p['num']}. {p['title']}" if p["num"] else f"Введение. {p['title']}"
        lines.append(f"- **{label}** → [{p['file']}]({p['file'].replace(' ', '%20')})")
        try:
            for k, s in enumerate(summarize(p["file"], title=p["title"]), 1):
                lines.append(f"  - {k}. {s}")
        except OSError:
            pass
    lines.append("")
lines.append("## Приложения")
lines.append("")
for title, slug, _ in backmatter:
    lines.append(f"- {title} → [z{slug}.md](z{slug}.md)")
lines.append("")
with open(os.path.join(OUT, "INDEX.md"), "w", encoding="utf-8") as f:
    f.write("\n".join(lines))
print("DONE INDEX")
