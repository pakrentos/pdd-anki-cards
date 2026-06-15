#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Парсер сохранённых страниц pdd24.com -> clauses.json + media/.
Каждый div.znakrow = один пункт/подпункт/определение ПДД."""
import re, copy, glob, json, os, shutil, html
from bs4 import BeautifulSoup, NavigableString, Tag

PAGES = "/home/user/pdd-anki-cards/source/pages"
OUT   = "/home/user/pdd-anki-cards/build"
MEDIA = os.path.join(OUT, "media")
os.makedirs(MEDIA, exist_ok=True)

SECTION_TITLES = {
 1:"Общие положения",2:"Общие обязанности водителей",3:"Применение специальных сигналов",
 4:"Обязанности пешеходов",5:"Обязанности пассажиров",6:"Сигналы светофора и регулировщика",
 7:"Применение аварийной сигнализации и знака аварийной остановки",8:"Начало движения, маневрирование",
 9:"Расположение транспортных средств на проезжей части",10:"Скорость движения",
 11:"Обгон, опережение, встречный разъезд",12:"Остановка и стоянка",13:"Проезд перекрестков",
 14:"Пешеходные переходы и места остановок маршрутных транспортных средств",
 15:"Движение через железнодорожные пути",16:"Движение по автомагистралям",17:"Движение в жилых зонах",
 18:"Приоритет маршрутных транспортных средств",
 19:"Пользование внешними световыми приборами и звуковыми сигналами",
 20:"Буксировка механических транспортных средств",21:"Учебная езда",22:"Перевозка людей",
 23:"Перевозка грузов",24:"Дополнительные требования к движению велосипедистов и водителей мопедов",
 25:"Дополнительные требования к движению гужевых повозок, а также к прогону животных",
 26:"Нормы времени управления транспортным средством и отдыха",
}

# --- очистка SEO-вставок pdd24, восстановление официальной формулировки ---
SEO_SUBS = [
 (r"(Правил[а-я]*)\s+дорожного\s+движения\s+2026\s*года", r"\1 дорожного движения"),
 (r"(Правил[а-я]*)\s+дорожного\s+движения\s+2026\s+России\(РФ\)", r"\1 дорожного движения Российской Федерации"),
 (r"(Правил[а-я]*)\s+дорожного\s+движения\s+2026", r"\1 дорожного движения Российской Федерации"),
 (r"Российской\s+Федерации\(РФ\)", "Российской Федерации"),
 (r"России\(РФ\)", "Российской Федерации"),
 (r"\(РФ\)", ""),
 (r"ПДД\s+2026", "ПДД"),
 (r"(Правил[а-я]*)\s+2026", r"\1"),
 (r"\s+2026\s+года", ""),
 (r"\bв\s+2026\s+году\b", ""),
]
def clean_text(t):
    for pat, rep in SEO_SUBS:
        t = re.sub(pat, rep, t)
    t = t.replace(" ", " ")
    t = re.sub(r"\s+([,.;:])", r"\1", t)      # пробел перед знаком препинания
    t = re.sub(r"[ \t]+", " ", t)
    t = re.sub(r"\s*\n\s*", "\n", t)
    t = re.sub(r"\n{3,}", "\n\n", t)
    return t.strip()

def load(f):
    return BeautifulSoup(open(f, encoding="utf-8", errors="replace").read(), "lxml")

def collect_media(soup, used):
    for img in soup.find_all("img"):
        src = img.get("src", "")
        base = os.path.basename(src).split("?")[0]
        if re.match(r"^(z|r)[0-9]", base):  # только знаки/разметка/регулировщик
            used.add((src, base))

def render_answer(row):
    """Чистый HTML ответа: сохраняем текст, картинки знаков (src=basename),
    списки -> строки с •, убираем мусор."""
    r = copy.copy(row)
    for hr in r.find_all("hr"): hr.decompose()
    for b in r.find_all(["script","style"]): b.decompose()
    # развернуть ссылки
    for a in r.find_all("a"):
        a.replace_with(*a.contents) if a.contents else a.decompose()
    # картинки -> только знаки
    for img in r.find_all("img"):
        base = os.path.basename(img.get("src","")).split("?")[0]
        if re.match(r"^(z|r)[0-9]", base):
            new = BeautifulSoup(f'<img src="{base}" class="sign">', "lxml").img
            img.replace_with(new)
        else:
            img.decompose()
    # footnote-маркеры **
    for b in r.find_all("b"):
        if b.get_text(strip=True) == "**":
            b.decompose()
    # построчно: <li> -> "• ", блочные -> перенос
    parts = []
    def walk(node):
        for ch in node.children:
            if isinstance(ch, NavigableString):
                parts.append(re.sub(r"\s+", " ", str(ch)))
            elif isinstance(ch, Tag):
                if ch.name == "img":
                    parts.append(f'@@IMG:{ch.get("src")}@@')
                elif ch.name == "li":
                    parts.append("\n• "); walk(ch)
                elif ch.name in ("p","div","ul","ol","br","tr"):
                    walk(ch); parts.append("\n")
                elif ch.name == "dfn":
                    parts.append(ch.get_text())
                else:
                    walk(ch)
    walk(r)
    raw = "".join(parts)
    raw = clean_text(raw)
    raw = re.sub(r"•\s*\n+\s*", "• ", raw)   # маркер списка на одной строке с текстом
    # экранируем как html, потом возвращаем переносы/картинки
    out = html.escape(raw)
    out = out.replace("\n", "<br>")
    out = re.sub(r"@@IMG:([^@]+)@@", r'<img src="\1" class="sign">', out)
    out = re.sub(r"(<br>\s*)+", "<br>", out)
    return out.strip()

ID_RE = re.compile(r"^\s*([0-9]+(?:\.[0-9]+)+(?:\(\d+\))?)\.?")

def main():
    used_media = set()
    clauses = []
    for f in sorted(glob.glob(os.path.join(PAGES, "*.html"))):
        soup = load(f)
        collect_media(soup, used_media)
        rows = soup.select("div.znakrow")
        # секция = из первого нумерованного ряда
        sec = None
        for row in rows:
            m = ID_RE.match(row.get_text(" ", strip=True))
            if m:
                sec = int(m.group(1).split(".")[0]); break
        for row in rows:
            txt = clean_text(row.get_text(" ", strip=True))
            dfn = row.find("dfn")
            m = ID_RE.match(txt)
            if m:
                cid = m.group(1)
                term = None
            elif dfn:                       # определение из 1.2
                cid = "1.2"
                term = dfn.get_text(strip=True).strip('"« »')
            else:
                continue                    # служебный ряд без номера
            ans = render_answer(row)
            imgs = re.findall(r'<img src="([^"]+)"', ans)
            clauses.append({
                "section": sec,
                "section_title": SECTION_TITLES.get(sec,""),
                "id": cid,
                "term": term,
                "text": txt,
                "answer_html": ans,
                "images": imgs,
            })
    # копируем медиа
    copied = 0
    for src, base in used_media:
        # ищем файл по имени в любом _files
        hits = glob.glob(os.path.join(PAGES, "**", base), recursive=True)
        if hits:
            shutil.copy(hits[0], os.path.join(MEDIA, base)); copied += 1
    json.dump(clauses, open(os.path.join(OUT,"clauses.json"),"w",encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print(f"clauses: {len(clauses)} | media copied: {copied}")
    # сводка по секциям
    from collections import Counter
    c = Counter(x["section"] for x in clauses)
    for s in sorted(c): print(f"  раздел {s:>2}: {c[s]:>3}  {SECTION_TITLES.get(s,'')[:45]}")
    defs = [x for x in clauses if x["term"]]
    print("определений (1.2):", len(defs))

if __name__ == "__main__":
    main()
