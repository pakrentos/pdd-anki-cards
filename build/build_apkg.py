#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Сборка колоды Anki (.apkg) и CSV из clauses.json + questions.json."""
import json, os, re, html, csv, hashlib
import genanki

BUILD = "/home/user/pdd-anki-cards/build"
MEDIA = os.path.join(BUILD, "media")
OUT   = "/home/user/pdd-anki-cards"

def sid(s):  # стабильный id из строки
    return int(hashlib.md5(s.encode()).hexdigest()[:8], 16)

clauses = json.load(open(os.path.join(BUILD, "clauses.json"), encoding="utf-8"))
Q = json.load(open(os.path.join(BUILD, "questions.json"), encoding="utf-8"))

# выкинуть отменённые/исключённые пункты-заглушки
def repealed(c):
    return bool(re.match(r"^\s*\S+\.?\s*(Утратил силу|Утратили силу|Исключ[её]н)", c["text"]))
clauses = [c for c in clauses if not repealed(c)]
# выкинуть «шапку» 1.2 (она дублирует все определения, у каждого свой карточка)
clauses = [c for c in clauses if not (c["id"] == "1.2" and not c["term"])]

MODEL = genanki.Model(
    sid("pdd-rf-2026-model-v1"),
    "ПДД РФ — пункт",
    fields=[
        {"name": "Question"},
        {"name": "Answer"},
        {"name": "Number"},
        {"name": "Section"},
    ],
    templates=[{
        "name": "Правило",
        "qfmt": '<div class="q">{{Question}}</div>',
        "afmt": ('<div class="q">{{Question}}</div><hr id="answer">'
                 '<div class="a">{{Answer}}</div>'
                 '<div class="meta">📕 {{Number}}<br>{{Section}}</div>'),
    }],
    css="""
.card{font-family:-apple-system,Segoe UI,Roboto,Arial,sans-serif;font-size:19px;
 line-height:1.5;color:#1a1a1a;background:#fafafa;text-align:left;max-width:720px;
 margin:0 auto;padding:14px 18px;}
.q{font-weight:600;color:#0b3d91;}
.a{margin-top:4px;}
.a img.sign{height:38px;vertical-align:middle;margin:0 2px;}
hr#answer{border:none;border-top:2px solid #0b3d91;margin:12px 0;}
.meta{margin-top:16px;padding-top:8px;border-top:1px dashed #bbb;
 font-size:15px;color:#555;}
ul{margin:4px 0 4px 0;padding-left:20px;}
""",
)

# раздел -> отдельная подколода для удобной выборочной зубрёжки
ROOT = "ПДД РФ 2026 (правила по пунктам)"
decks = {}
def deck_for(sec, title):
    if sec not in decks:
        name = f"{ROOT}::{sec:02d}. {title}"
        decks[sec] = genanki.Deck(sid(name), name)
    return decks[sec]

media_used = set()
n_cards = 0
csv_rows = []

for c in sorted(clauses, key=lambda x: (x["section"],
              [int(p) for p in re.findall(r"\d+", x["id"])])):
    sec, sect = c["section"], c["section_title"]
    if c["term"]:
        question = f'Дайте определение понятия «{c["term"]}» в ПДД.'
    else:
        question = Q.get(c["id"])
        if not question:
            continue
    answer = c["answer_html"]
    number = f'Пункт {c["id"]}'
    section = f'Раздел {sec} «{sect}»'
    note = genanki.Note(model=MODEL,
                        fields=[question, answer, number, section],
                        tags=[f"раздел_{sec:02d}",
                              "определение" if c["term"] else "пункт"])
    deck_for(sec, sect).add_note(note)
    n_cards += 1
    for im in c["images"]:
        p = os.path.join(MEDIA, im)
        if os.path.exists(p): media_used.add(p)
    # csv (картинки -> текстовая пометка)
    csv_ans = re.sub(r'<img src="([^"]+)"[^>]*>',
                     lambda m: f'[знак {m.group(1)}]', answer).replace("<br>", "\n")
    csv_ans = re.sub(r"<[^>]+>", "", csv_ans)
    csv_rows.append([question, csv_ans, number, section])

pkg = genanki.Package([decks[s] for s in sorted(decks)])
pkg.media_files = sorted(media_used)
apkg_path = os.path.join(OUT, "ПДД_РФ_2026_по_пунктам.apkg")
pkg.write_to_file(apkg_path)

csv_path = os.path.join(OUT, "ПДД_РФ_2026_по_пунктам.csv")
with open(csv_path, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.writer(f, delimiter=";")
    w.writerow(["Вопрос", "Ответ", "Номер", "Раздел"])
    w.writerows(csv_rows)

print(f"карточек: {n_cards}")
print(f"подколод (разделов): {len(decks)}")
print(f"картинок включено: {len(media_used)}")
print(f"apkg: {apkg_path} ({os.path.getsize(apkg_path)//1024} КБ)")
print(f"csv:  {csv_path} ({os.path.getsize(csv_path)//1024} КБ)")
