#!/usr/bin/env python3
"""
Morning Briefing builder.

Re-derives briefing-data.js every run from Kramer's live KRAMOS files so the
auto-playing slideshow (index.html) shows fresh info each morning:

  - wins (yesterday + this week)  <-  priorities.md  "Recently Accomplished"
  - P1s + top P2s                   <-  priorities.md (filtered for the public site)
  - two "what to work on" picks    <-  serendipity.json
  - today's calendar + 3 headlines <-  briefing-feed.json (the live external bits)

The local-file sections are fully autonomous, so this can be cron'd. The feed
file holds the parts that need a connected session (Cadence pulls the calendar,
Pax pulls headlines); if it's missing, those slides degrade gracefully.

Usage:  python3 build_briefing.py            # builds for today
        python3 build_briefing.py 2026-06-12 # builds as if it were this date
"""

import json, re, sys
from datetime import datetime, timedelta, date
from pathlib import Path

HERE = Path(__file__).resolve().parent

def _find_repo(start):
    """Walk up until we hit the repo root (the dir holding priorities.md / CLAUDE.md).
    Robust to symlinked 'coding projects' folders that confuse parents[]."""
    for d in [start, *start.parents]:
        if (d / "priorities.md").exists() and (d / "CLAUDE.md").exists():
            return d
    return start.parents[2]  # fallback to the documented layout

REPO = _find_repo(HERE)

PRIORITIES = REPO / "priorities.md"
ARCHIVE    = REPO / "pastWork" / "priorities-archive-2026.md"   # wins live here since the Oct 2026 split
PEOPLE_DIR = Path.home() / "Dropbox" / "KRAMOS" / "people"
SERENDIPITY= REPO / "serendipity.json"
# Daily Korean reading (Kramer, 2026-12-18): a fixed bank of 3-sentence passages, 19 of 20
# words known plus one new word, built and checked in scripts/build-tools/korean_reading/.
KOREAN_BANK = REPO / "scripts" / "build-tools" / "korean_reading" / "bank.json"
KOREAN_START = date(2026, 12, 19)   # passage 1 runs this day, then one a day, cycling
FEED       = HERE / "briefing-feed.json"
OUT        = HERE / "briefing-data.js"
SCHEDULES  = REPO / "knowledge" / "Berklee Courses" / "course-schedules"

CHANNEL_NOTES = REPO / "Owner's Inbox" / "the-daily-briefing" / "watson" / "channel-notes"
CHANNELS_JSON = REPO / "scripts" / "utilities" / "channel_miner" / "channels.json"

SEMESTER_RE = re.compile(r"\b(Spring|Summer|Fall|Winter)\s+(20\d{2})\b", re.IGNORECASE)


def is_term_over(name, today):
    """A project named after a semester (e.g. 'LHUM400 Summer 2026') is stale
    once that semester's own course-schedules end date has passed. Same signal
    the dashboard's 'term over, archive?' prompt uses, applied here so an
    unattended nightly build doesn't need a human to click it."""
    m = SEMESTER_RE.search(name)
    if not m:
        return False
    season, year = m.group(1).lower(), m.group(2)
    schedule_file = SCHEDULES / f"{season}-{year}.json"
    if not schedule_file.exists():
        return False
    try:
        data = json.loads(schedule_file.read_text(encoding="utf-8"))
        end = data.get("endDate")
        return bool(end) and date.fromisoformat(end) < today
    except (ValueError, json.JSONDecodeError):
        return False

MONTHS = {m: i for i, m in enumerate(
    ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"], start=1)}


def parse_win_date(tag, year):
    """'Jun 12' -> date(2026,6,12), best-effort."""
    m = re.match(r"([A-Za-z]{3,9})\s+(\d{1,2})", tag.strip())
    if not m:
        return None
    mon = MONTHS.get(m.group(1)[:3].title())
    if not mon:
        return None
    try:
        return date(year, mon, int(m.group(2)))
    except ValueError:
        return None


def load_wins(today):
    """Parse the 'Recently Accomplished' bullets in priorities.md.

    Each line looks like:  - <text> -- Jun 12 (Team, Team)
    Returns (yesterday_list, week_list) of {text, team, date}.
    """
    # Wins moved to the archive's "## Accomplished" (newest first); the old
    # "Recently Accomplished" block in priorities.md is still read if present.
    block = []
    for src, head in ((ARCHIVE, "## accomplished"), (PRIORITIES, "## recently accomplished")):
        if not src.exists():
            continue
        grab = False
        for ln in src.read_text(encoding="utf-8").splitlines():
            t = ln.strip()
            if t.startswith("## ") or t.startswith("### "):
                grab = t.lower().startswith(head) and t.startswith("## ")
                continue
            if grab and t.startswith("- "):
                block.append(t[2:])

    wins = []
    for raw in block:
        # split off trailing date + team:  text -- Jun 12 (A, B)
        raw = re.sub(r"\s*\(`[^`]*`[^)]*\)", "", raw)   # file paths stay off the public page
        raw = re.sub(r"`[^`]*`", "", raw)
        m = re.search(r"\s--\s([A-Za-z]{3,9}\s+\d{1,2})\s*(\(([^)]*)\))?\s*$", raw)
        wdate, team = None, ""
        text = raw
        if m:
            wdate = parse_win_date(m.group(1), today.year)
            team = (m.group(3) or "").strip()
            text = raw[:m.start()].strip()
        # strip any stray trailing markdown
        text = text.rstrip(" .")
        wins.append({"text": text, "team": team, "date": wdate})

    yesterday = today - timedelta(days=1)
    week_start = today - timedelta(days=7)
    y = [w for w in wins if w["date"] == yesterday]
    wk = [w for w in wins if w["date"] and week_start <= w["date"] <= today]
    return y, wk


# P1s and P2s (Kramer, 2026-12-19: replaces the project-timeline board, which went stale).
# The site is a PUBLIC repo, so this reads only "## P1" and "## Open Items" of priorities.md,
# skips the Finance subsection, any item naming a student on a course roster, and anything
# health or money shaped; it shows a short title and the next step, never paths.
SKIP_SUBSECTIONS = {"finance"}
SENSITIVE_RE = re.compile(r"dental|diabet|dexcom|glucose|blood sugar|insulin|doctor|health|weight|"
                          r"finance|fidelity|bofa|venmo|apple card|403\(b\)|portfolio|liabilit|loan|"
                          r"tax|bank|keel|ledger|privacy|filevault|password|secret|journal", re.I)
P2_SHOWN = 6


def _roster_names():
    names = set()
    if PEOPLE_DIR.exists():
        for d in PEOPLE_DIR.iterdir():
            if d.is_dir() and d.name != "attachments":
                for f in d.glob("*.md"):
                    for part in f.stem.split("-"):
                        if len(part) > 2:
                            names.add(part.lower())
    return names


def _span_word(m):
    """A backticked path or command becomes a plain word: the README, the script, the file."""
    t = m.group(1).strip()
    last = t.rstrip("/").split("/")[-1].split(" ")[-1]
    if "readme" in last.lower(): return "the README"
    if t.endswith("/"): return "the folder"
    if re.search(r"\.(sh|py|js|gs)$", last): return "the script"
    if "." in last: return "the file"
    return last


def _clean(text):
    text = re.sub(r"<!--.*?-->", "", text)
    text = re.sub(r"\[\[[^\]|]*\|([^\]]*)\]\]", r"\1", text)
    text = re.sub(r"\[\[([^\]]*)\]\]", r"\1", text)
    # paths and commands stay off the site: a backticked span shrinks to its last path piece
    text = re.sub(r"`([^`]*)`", _span_word, text)
    text = text.replace("**", "")
    text = re.sub(r"\(\s*[,;]?\s*\)", "", text)
    text = re.sub(r"\s+([,.;:])", r"\1", text)
    return re.sub(r"\s{2,}", " ", text).strip()


def _title(text):
    m = re.match(r"(.+?)(?::\s|\.\s|$)", text)
    t = (m.group(1) if m else text).strip()
    if len(t) <= 12:                                           # "LENS 101: 12 more ..." needs the rest
        m = re.match(r"(.+?)(?:\.\s|$)", text); t = m.group(1).strip()
    # drop asides like "(Theo)" or "(macOS security policy ...)"; keep short ones like "(Thu Jan 21)"
    t = re.sub(r"\s*\(([^)]*)\)", lambda m: m.group(0) if len(m.group(1)) <= 14 and re.search(r"\d", m.group(1)) else "", t)
    t = re.sub(r"\s*\([^)]*$", "", t)                          # an aside cut open by the colon
    return trim(t, 60)


def _next(text):
    m = re.search(r"\bNext(?: step)?s?:\s*(.+?)(?:\.\s|\.$|$)", text)
    if not m:
        m = re.search(r"\bDone when\s+(.+?)(?:\.\s|\.$|$)", text)
        return ("Done when " + trim(m.group(1), 120)) if m else ""
    return trim(m.group(1)[0].upper() + m.group(1)[1:], 120)


def trim(t, n):
    t = t.strip().rstrip(",;:")
    return t if len(t) <= n else t[:n].rsplit(" ", 1)[0].rstrip(",;:") + "…"


def _stamp(line, key):
    m = re.search(r"<!--%s:(\d{4}-\d{2}-\d{2})-->" % key, line)
    return datetime.strptime(m.group(1), "%Y-%m-%d").date() if m else None


def load_priorities(today):
    if not PRIORITIES.exists():
        return {"p1": [], "p2": [], "p2Total": 0}
    roster = _roster_names()
    section = sub = ""
    p1, p2 = [], []
    for line in PRIORITIES.read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            section = line[3:].lower(); sub = ""; continue
        if line.startswith("### "):
            sub = line[4:].strip().lower(); continue
        if not line.startswith("- [ ]"):
            continue
        if not (section.startswith("p1") or section.startswith("open items")):
            continue
        tier = "p1" if "<!--p1-->" in line else "p2" if "<!--p2-->" in line else None
        if not tier or sub in SKIP_SUBSECTIONS:
            continue
        raw = line[5:]
        words = set(re.findall(r"[a-z]+", re.sub(r"<!--.*?-->", "", raw).lower()))
        if words & roster or SENSITIVE_RE.search(raw):
            continue
        text = _clean(raw)
        touched = _stamp(line, "touched") or _stamp(line, "added")
        item = {"title": _title(text), "next": _next(text),
                "age": (today - touched).days if touched else None, "_t": touched or date.min}
        (p1 if tier == "p1" else p2).append(item)
    # P2s: the most recently touched few; the rest are counted, not shown
    p2.sort(key=lambda i: i["_t"], reverse=True)
    total = len(p2)
    for i in p1 + p2:
        i["stale"] = i["age"] is not None and i["age"] > (14 if i in p1 else 45)
        del i["_t"]
    return {"p1": p1, "p2": p2[:P2_SHOWN], "p2Total": total}


def load_workon():
    if not SERENDIPITY.exists():
        return []
    data = json.loads(SERENDIPITY.read_text(encoding="utf-8"))
    picks = []
    for s in data.get("suggestions", [])[:2]:
        picks.append({"verb": s.get("verb", "Try"),
                      "title": s.get("title", ""),
                      "action": s.get("action") or s.get("description", "")})
    return picks


def load_channel_notes(today, force=False):
    """Channel Miner on the Monday briefing (Kramer, Slack 2026-12-12).

    The miner runs Sundays 8pm; on Mondays this lists every video mined in the
    last 7 days: title, link and the note's one-line takeaway. Other days: None.
    Only the title, the YouTube link and that one line go on the page; the full
    notes and transcripts stay local."""
    if today.weekday() != 0 and not force:
        return None
    state_file = CHANNEL_NOTES / "state.json"
    if not state_file.exists():
        return None
    try:
        state = json.loads(state_file.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None
    names = {}
    try:
        raw = json.loads(CHANNELS_JSON.read_text(encoding="utf-8"))
        for c in (raw.get("channels", []) if isinstance(raw, dict) else raw):
            names[c.get("slug")] = c.get("name")
    except (OSError, json.JSONDecodeError, AttributeError):
        pass
    items = []
    for vid, v in state.items():
        if not isinstance(v, dict) or v.get("status") != "done" or not v.get("note"):
            continue
        try:
            mined = date.fromisoformat(v.get("mined", ""))
        except ValueError:
            continue
        if not (today - timedelta(days=7) <= mined <= today):
            continue
        take = ""
        note = CHANNEL_NOTES / v["note"]
        if note.exists():
            for ln in note.read_text(encoding="utf-8").splitlines():
                if ln.startswith("INDEX:"):
                    take = ln[6:].strip()
                    break
        if not take:
            continue
        take = re.sub(r"`[^`]*`", "", take).replace("KRAMOS", "the system").replace("\u2014", ",")
        items.append({"source": names.get(v.get("channel")) or "One-off video",
                      "title": v.get("title", ""),
                      "date": v.get("date", ""),
                      "take": take,
                      "link": f"https://www.youtube.com/watch?v={vid}"})
    items.sort(key=lambda x: x["date"], reverse=True)
    return {"items": items[:6]} if items else None


def load_feed():
    if not FEED.exists():
        return {}
    return json.loads(FEED.read_text(encoding="utf-8"))


def shorten(text, n=150):
    return text if len(text) <= n else text[:n - 1].rstrip() + "…"


# Weekly language rotation (Kramer, voice memo 2026-12-19): Mon ko, Tue zh, Wed ko, Thu ja, Fri ko,
# Sat fr, Sun pt. Korean uses the original bank; other languages read
# scripts/build-tools/language_reading/<lang>/bank.json (same passage shape, sentence text in "text").
# A language with no bank yet falls back to Korean so the briefing never loses its slot.
LANG_BY_WEEKDAY = {0: "ko", 1: "zh", 2: "ko", 3: "ja", 4: "ko", 5: "fr", 6: "pt"}   # Monday = 0
LANG_INFO = {
    "ko": ("Korean", "ko-KR", "A1-A2"), "zh": ("Mandarin", "zh-CN", "A1-A2"),
    "ja": ("Japanese", "ja-JP", "A2"), "fr": ("French", "fr-FR", "C1"), "pt": ("Portuguese", "pt-BR", "C1"),
}
LANG_BANKS = REPO / "scripts" / "build-tools" / "language_reading"
WORD_LOG = Path.home() / "Dropbox" / "KRAMOS" / "language-reading-log.csv"


def _bank_path(lang):
    return KOREAN_BANK if lang == "ko" else LANG_BANKS / lang / "bank.json"


def log_words(today, p):
    """Append the words targeted today to the CSV (one row per word, once per date+language).
    Columns: date, lang, passage_id, role (target = the new word, seen = every other word), word, lemma, meaning."""
    import csv
    try:
        WORD_LOG.parent.mkdir(parents=True, exist_ok=True)
        iso = today.isoformat()
        if WORD_LOG.exists():
            with WORD_LOG.open(encoding="utf-8", newline="") as f:
                if any(r[:2] == [iso, p["lang"]] for r in csv.reader(f)):
                    return
        ch = p["challenge"]
        rows = [[iso, p["lang"], p.get("id", ""), "target", ch["ko"], ch["ko"], ch["en"]]]
        seen = set()
        for s in p["sentences"]:
            for t in s.get("tokens", []):
                if t.get("challenge") or t.get("lemma") in seen:
                    continue
                seen.add(t.get("lemma"))
                rows.append([iso, p["lang"], p.get("id", ""), "seen", t["t"], t.get("lemma", t["t"]), t.get("en", "")])
        new = not WORD_LOG.exists()
        with WORD_LOG.open("a", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            if new:
                w.writerow(["date", "lang", "passage_id", "role", "word", "lemma", "meaning"])
            w.writerows(rows)
    except Exception as e:
        print(f"  word log failed: {e}")


def load_korean(today):
    """Today's reading (name kept for the feed key). Language comes from the weekday; day N since
    KOREAN_START picks bank[N % len]. Missing bank -> falls back to Korean; no Korean bank -> None."""
    want = LANG_BY_WEEKDAY[today.weekday()]
    lang = want
    try:
        bank = json.loads(_bank_path(lang).read_text(encoding="utf-8"))["passages"]
    except Exception:
        bank = []
    if not bank:
        lang = "ko"
        try:
            bank = json.loads(KOREAN_BANK.read_text(encoding="utf-8"))["passages"]
        except Exception:
            return None
    if not bank:
        return None
    # each language steps one passage per day it is scheduled, not per calendar day
    nth = sum(1 for k in range((today - KOREAN_START).days + 1)
              if LANG_BY_WEEKDAY[(KOREAN_START + timedelta(days=k)).weekday()] == lang) - 1
    i = max(nth, 0) % len(bank)
    p = dict(bank[i])
    p.pop("_stats", None)
    p["day"] = i + 1
    p["of"] = len(bank)
    name, voice, level = LANG_INFO[lang]
    p.update(lang=lang, lang_name=name, voice=voice, level=level, wanted=want)
    for s in p.get("sentences", []):
        if "ko" not in s and "text" in s:
            s["ko"] = s["text"]
    ch = p.get("challenge", {})
    if "ko" not in ch and "word" in ch:
        ch["ko"] = ch["word"]
    # ten picture words per passage (Wikipedia images, fetch_images.py); none -> no picture slides
    try:
        img = KOREAN_BANK.parent / "images.json" if lang == "ko" else _bank_path(lang).parent / "images.json"
        pics = json.loads(img.read_text(encoding="utf-8")).get(str(p.get("n")), [])
        for w in pics:
            if "ko" not in w and "word" in w:
                w["ko"] = w["word"]
        p["pictures"] = [w for w in pics if (HERE / w["img"]).exists()]
    except Exception:
        p["pictures"] = []
    log_words(today, p)
    return p


def build(today):
    y_wins, wk_wins = load_wins(today)
    prio = load_priorities(today)
    workon = load_workon()
    feed = load_feed()
    fresh = str(feed.get("_updated", "")) == today.isoformat()

    # cover line: a warm one-liner summarizing the state of things
    n_week = len(wk_wins)
    n_p1 = len(prio["p1"])
    stale_p1 = [p["title"] for p in prio["p1"] if p["stale"]]
    bits = []
    if n_week:
        bits.append(f"{n_week} thing{'s' if n_week != 1 else ''} shipped this week")
    if n_p1:
        bits.append(f"{n_p1} P1{'s' if n_p1 != 1 else ''} on the board")
    cover = ". ".join(b.capitalize() if i == 0 else b for i, b in enumerate(bits)) or \
        "A fresh page. Let's see what today wants to be."
    cover += "."
    if stale_p1:
        cover += f" {stale_p1[0]} has gone quiet."

    data = {
        "date": today.isoformat(),
        "builtAt": today.isoformat(),
        "dayName": today.strftime("%A"),
        "dateLong": today.strftime("%B %-d, %Y"),
        "coverLine": cover,
        "yesterdayLabel": (today - timedelta(days=1)).strftime("%A"),
        "yesterday": [{"text": shorten(w["text"]), "team": w["team"]} for w in y_wins[:6]],
        "weekWinCount": n_week,
        "weekHighlights": [{"text": shorten(w["text"], 120)} for w in wk_wins[:6]],
        "priorities": prio,
        "today": feed.get("today", []),
        "twoWeeks": feed.get("twoWeeks", []),
        "workOn": workon,
        "headlines": feed.get("headlines", []),
        "feedNews": feed.get("feedNews", []),
        "wordCloud": feed.get("wordCloud", []),
        "frontier": feed.get("frontier"),
        "channels": load_channel_notes(today),   # Mondays only
        # the daily pieces only show on the day they were written, never a day late
        "hook": feed.get("hook") if fresh else None,
        "lead": feed.get("lead") if fresh else None,
        # graph of the day removed 2026-12-18 (Kramer: the guess-and-click slide was useless)
        "korean": load_korean(today),
        "argue": feed.get("argue") if fresh else None,
        "closeLine": feed.get("closeLine", "Open something. The drop is data."),
        "closeSub": feed.get("closeSub",
                             "Tap through anytime — the briefing rebuilds itself each morning."),
    }

    js = "window.BRIEFING = " + json.dumps(data, ensure_ascii=False, indent=2) + ";\n"
    OUT.write_text(js, encoding="utf-8")
    return data


if __name__ == "__main__":
    if len(sys.argv) > 1:
        today = datetime.strptime(sys.argv[1], "%Y-%m-%d").date()
    else:
        today = date.today()
    d = build(today)
    print(f"Built briefing for {d['dateLong']}:")
    print(f"  yesterday wins : {len(d['yesterday'])}")
    print(f"  week wins      : {d['weekWinCount']}")
    print(f"  P1 / P2 shown  : {len(d['priorities']['p1'])} / {len(d['priorities']['p2'])} of {d['priorities']['p2Total']}")
    print(f"  today events   : {len(d['today'])}")
    print(f"  two-week items : {len(d['twoWeeks'])}")
    print(f"  work-on picks  : {len(d['workOn'])}")
    print(f"  headlines      : {len(d['headlines'])}")
    print(f"  feed news      : {len(d['feedNews'])}")
    print(f"  korean reading : {('#%d %s' % (d['korean']['n'], d['korean']['challenge']['ko'])) if d.get('korean') else 'none'}")
    print(f"  frontier items : {len((d.get('frontier') or {}).get('items', []))}")
    print(f"  channel videos : {len((d.get('channels') or {}).get('items', []))}")
    print(f"  word cloud     : {len(d['wordCloud'])}")
    print(f"  -> {OUT}")
