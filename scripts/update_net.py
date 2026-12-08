"""Fetch the NCAA's men's basketball NET rankings and save them for the app as docs/data/net.json.

Runs once a day on GitHub's servers (see .github/workflows/net.yml), so the app can read NET from its
own site: the NCAA doesn't let other websites read its pages directly.

Each school is matched to its ESPN team id, so the app can show logos and open team pages.
Exits with an error (and leaves the old file alone) if the page can't be read properly.
"""
import html, json, re, sys, urllib.request
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path

NCAA_URL = "https://www.ncaa.com/rankings/basketball-men/d1/ncaa-mens-basketball-net-rankings"
# Same data as JSON, from a public service that mirrors NCAA.com (used only if the NCAA page can't be read)
MIRROR_URL = "https://ncaa-api.henrygd.me/rankings/basketball-men/d1/ncaa-mens-basketball-net-rankings"
ESPN_STANDINGS = "https://site.api.espn.com/apis/v2/sports/basketball/mens-college-basketball/standings?group=50&season={season}"
OUT = Path(__file__).resolve().parent.parent / "docs" / "data" / "net.json"
UA = {"User-Agent": "Mozilla/5.0 (Hoops scores app; daily NET update)", "Accept": "text/html,application/json"}

# NCAA spellings that don't line up with ESPN's on their own (normalized NCAA name -> normalized ESPN name)
NCAA_TO_ESPN = {
    "southern california": "usc", "uconn": "uconn", "connecticut": "uconn", "miami (fl)": "miami", "miami (oh)": "miami (oh)",
    "st johns (ny)": "st johns", "saint marys (ca)": "saint marys", "ole miss": "ole miss", "mississippi": "ole miss",
    "lsu": "lsu", "nc state": "nc state", "north carolina st": "nc state", "unc wilmington": "unc wilmington", "uncw": "unc wilmington",
    "liu": "long island university", "fla atlantic": "florida atlantic", "fau": "florida atlantic", "fgcu": "florida gulf coast",
    "uic": "uic", "illinois chicago": "uic", "umass": "massachusetts", "umass lowell": "umass lowell", "ucf": "ucf",
    "utep": "utep", "utsa": "utsa", "ut arlington": "ut arlington", "ut martin": "ut martin", "unlv": "unlv", "byu": "byu", "vcu": "vcu",
    "smu": "smu", "tcu": "tcu", "etsu": "east tennessee state", "east tenn st": "east tennessee state", "siue": "siu edwardsville",
    "southern ill": "southern illinois", "northern ill": "northern illinois", "western ill": "western illinois", "eastern ill": "eastern illinois",
    "western ky": "western kentucky", "eastern ky": "eastern kentucky", "northern ky": "northern kentucky", "western mich": "western michigan",
    "eastern mich": "eastern michigan", "central mich": "central michigan", "middle tenn": "middle tennessee", "south fla": "south florida",
    "ga southern": "georgia southern", "georgia st": "georgia state", "app state": "app state", "appalachian st": "app state",
    "coastal caro": "coastal carolina", "col of charleston": "charleston", "college of charleston": "charleston", "charleston": "charleston",
    "loyola chicago": "loyola chicago", "loyola maryland": "loyola maryland", "loyola marymount": "loyola marymount", "lmu (ca)": "loyola marymount",
    "saint francis (pa)": "saint francis", "st francis (pa)": "saint francis", "mount st marys": "mount st marys",
    "army west point": "army", "army": "army", "navy": "navy", "penn": "pennsylvania", "pitt": "pittsburgh",
    "hawaii": "hawaii", "hawai'i": "hawaii", "seattle u": "seattle u", "seattle": "seattle u",
    "cal st fullerton": "cal state fullerton", "csu fullerton": "cal state fullerton", "csun": "cal state northridge",
    "cal st northridge": "cal state northridge", "csu bakersfield": "cal state bakersfield", "cal st bakersfield": "cal state bakersfield",
    "uc santa barbara": "uc santa barbara", "uc san diego": "uc san diego", "uc davis": "uc davis", "uc irvine": "uc irvine", "uc riverside": "uc riverside",
    "aandm-corpus christi": "texas aandm-corpus christi", "mississippi valley": "mississippi valley state", "texas a&m-cc": "texas aandm-corpus christi", "a&m-corpus christi": "texas aandm-corpus christi", "tamu-cc": "texas aandm-corpus christi",
    "ualr": "little rock", "little rock": "little rock", "ul monroe": "ul monroe", "la-monroe": "ul monroe", "louisiana": "louisiana",
    "mcneese": "mcneese", "mcneese st": "mcneese", "se louisiana": "se louisiana", "southeastern la": "se louisiana", "southeastern louisiana": "se louisiana",
    "nicholls": "nicholls", "nicholls st": "nicholls", "sfa": "stephen f austin", "stephen f austin": "stephen f austin",
    "prairie view": "prairie view aandm", "alcorn": "alcorn state", "miss valley st": "mississippi valley state",
    "ark-pine bluff": "arkansas-pine bluff", "uapb": "arkansas-pine bluff", "bethune-cookman": "bethune-cookman",
    "fdu": "fairleigh dickinson", "njit": "njit", "umbc": "umbc", "umes": "maryland eastern shore", "md-east shore": "maryland eastern shore",
    "south carolina st": "south carolina state", "nc a&t": "north carolina aandt", "nc central": "north carolina central",
    "central conn st": "central connecticut", "central conn": "central connecticut", "queens (nc)": "queens university", "queens": "queens university",
    "st thomas (mn)": "st thomas-minnesota", "st thomas": "st thomas-minnesota", "omaha": "omaha", "neb omaha": "omaha",
    "south dakota st": "south dakota state", "north dakota st": "north dakota state", "kansas city": "kansas city", "umkc": "kansas city",
    "purdue fort wayne": "purdue fort wayne", "iupui": "iu indianapolis", "iu indy": "iu indianapolis",
    "detroit mercy": "detroit mercy", "gardner-webb": "gardner-webb", "presbyterian": "presbyterian",
    "usc upstate": "south carolina upstate", "unc asheville": "unc asheville", "unc greensboro": "unc greensboro", "uncg": "unc greensboro",
    "sam houston": "sam houston", "sam houston st": "sam houston", "tarleton st": "tarleton state", "ut rio grande valley": "ut rio grande valley",
    "utrgv": "ut rio grande valley", "grambling": "grambling", "grambling st": "grambling", "southern u": "southern", "southern univ": "southern",
}

import unicodedata
NCAA_ABBR = [(r"\bcolo\b","colorado"),(r"\bark\b","arkansas"),(r"\bwash\b","washington"),(r"\bmo\b","missouri"),(r"\bcaro\b","carolina"),
    (r"\bla\b","louisiana"),(r"\bga\b","georgia"),(r"\bariz\b","arizona"),(r"\bala\b","alabama"),(r"\bind\b","indiana"),(r"\bval\b","valley"),
    (r"\bfla\b","florida"),(r"\bmich\b","michigan"),(r"\bill\b","illinois"),(r"\bky\b","kentucky"),(r"\btenn\b","tennessee"),(r"\bconn\b","connecticut"),
    (r"\bmiss\b","mississippi"),(r"\bokla\b","oklahoma"),(r"\btex\b","texas"),(r"\bneb\b","nebraska"),(r"\bcal\b","cal"),(r"\buniversity\b",""),
    (r"\bst$","state"),(r"\bst\b(?= \()","state")]
def expand(n):
    """NCAA short forms ('northern colo', 'southeast mo st') -> full words ('northern colorado', 'southeast missouri state')."""
    for pat, rep_ in NCAA_ABBR: n = re.sub(pat, rep_, n)
    return re.sub(r"\s+", " ", n).strip()

def norm(s):
    s = unicodedata.normalize("NFKD", html.unescape(s or "")).encode("ascii", "ignore").decode()   # San José -> San Jose
    s = s.lower().replace("&", "and").replace(".", "").replace("'", "").replace("’", "")
    s = re.sub(r"\s+", " ", s).strip()
    return s

def get(url, timeout=30):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")

class TableParser(HTMLParser):
    """Collects every table on the page as a list of rows of cell texts."""
    def __init__(self):
        super().__init__(); self.tables = []; self.row = None; self.cell = None; self.depth = 0
    def handle_starttag(self, tag, attrs):
        if tag == "table": self.depth += 1; self.tables.append([])
        elif tag == "tr" and self.depth: self.row = []
        elif tag in ("td", "th") and self.row is not None: self.cell = []
    def handle_endtag(self, tag):
        if tag in ("td", "th") and self.cell is not None and self.row is not None:
            self.row.append(re.sub(r"\s+", " ", "".join(self.cell)).strip()); self.cell = None
        elif tag == "tr" and self.row is not None:
            if self.row: self.tables[-1].append(self.row)
            self.row = None
        elif tag == "table" and self.depth: self.depth -= 1
    def handle_data(self, data):
        if self.cell is not None: self.cell.append(data)

def rows_from_ncaa_html(page):
    p = TableParser(); p.feed(page)
    table = max(p.tables, key=len) if p.tables else []
    if len(table) < 2: raise ValueError("no NET table found on the NCAA page")
    head = [norm(h) for h in table[0]]
    body = [dict(zip(head, r)) for r in table[1:] if len(r) >= 3]
    through = ""
    m = re.search(r"(?:Through Games|Through games)\s*([A-Za-z]{3,9}\.? \d{1,2},? \d{4}|\d{1,2}/\d{1,2}/\d{2,4})", page)
    if m: through = m.group(1)
    return head, body, through

def rows_from_mirror(text):
    j = json.loads(text)
    data = j.get("data") or []
    if not data: raise ValueError("mirror returned no rows")
    head = [norm(h) for h in data[0].keys()]
    body = [{norm(k): str(v) for k, v in row.items()} for row in data]
    return head, body, j.get("updated", "")

def pick(row, *names):
    for n in names:
        for k, v in row.items():
            if k == n or k.startswith(n): return v
    return ""

def parse_through(text):
    """'Dec. 1, 2026', 'Apr. 06 2026' or '12/01/2026' -> a date, or None."""
    t = (text or "").replace(".", "").replace(",", "").strip()
    for fmt in ("%b %d %Y", "%B %d %Y", "%m/%d/%Y", "%m/%d/%y"):
        try: return datetime.strptime(t, fmt).replace(tzinfo=timezone.utc)
        except ValueError: pass
    return None

def espn_teams(season):
    j = json.loads(get(ESPN_STANDINGS.format(season=season)))
    teams = []
    for c in j.get("children", []):
        for e in c.get("standings", {}).get("entries", []):
            t = e.get("team", {})
            teams.append(t)
    return teams

def main():
    now = datetime.now(timezone.utc)
    season = now.year + 1 if now.month >= 7 else now.year      # ESPN names a season by the year it ends
    try:
        head, body, through = rows_from_ncaa_html(get(NCAA_URL)); source = "ncaa.com"
    except Exception as e:
        print(f"NCAA page unreadable ({e}); trying the mirror", file=sys.stderr)
        head, body, through = rows_from_mirror(get(MIRROR_URL)); source = "ncaa.com (via mirror)"
    print("columns:", head)

    teams = espn_teams(season)
    by_key = {}
    for t in teams:   # every way ESPN writes a school, pointing at its team
        for k in (t.get("location"), t.get("shortDisplayName"), t.get("displayName"), t.get("nickname"), t.get("abbreviation")):
            if k: by_key.setdefault(norm(k), t)
    for t in teams:   # school names win over short names and abbreviations when two teams share a spelling
        if t.get("location"): by_key[norm(t["location"])] = t

    def match(name):
        n = norm(name)
        e = expand(n)
        for cand in (n, NCAA_TO_ESPN.get(n, ""), e, NCAA_TO_ESPN.get(e, ""), re.sub(r"\s*\([^)]*\)", "", n), n.replace(" st", " state") if n.endswith(" st") else "",
                     re.sub(r"^st ", "saint ", n), re.sub(r"^saint ", "st ", n), re.sub(r"^saint ", "st ", e) + " (pa)"):
            if cand and cand in by_key: return by_key[cand]
        return None

    rows, unmatched = [], []
    for r in body:
        rank = re.sub(r"\D", "", pick(r, "rank"))
        school = pick(r, "school", "team")
        if not rank or not school: continue
        t = match(school)
        if not t: unmatched.append(school)
        prev = re.sub(r"\D", "", pick(r, "prev"))
        rows.append({
            "rank": int(rank), "prev": int(prev) if prev else None, "school": school,
            "id": t.get("id") if t else None, "abbr": t.get("abbreviation") if t else "", "espn": t.get("location") if t else "",
            "conf": pick(r, "conf"), "record": pick(r, "record"),
            "road": pick(r, "road"), "neutral": pick(r, "neutral"), "home": pick(r, "home"),
            "q1": pick(r, "quad 1", "q1"), "q2": pick(r, "quad 2", "q2"), "q3": pick(r, "quad 3", "q3"), "q4": pick(r, "quad 4", "q4"),
        })
    rows.sort(key=lambda x: x["rank"])
    # The NCAA keeps last season's final list up until the new one comes out: never save that as current.
    season_start = datetime(season - 1, 10, 15, tzinfo=timezone.utc)
    when = parse_through(through)
    games = [sum(int(x) for x in re.findall(r"\d+", r["record"])[:2]) for r in rows if re.search(r"\d+-\d+", r["record"])]
    most = max(games) if games else 0
    days_in = max(0, (now - season_start).days)
    if (when and when < season_start) or most > days_in / 2 + 4:
        # normal before the NCAA's first release of the season (early December): nothing to save yet
        print(f"{source} still shows an old season's NET (through {through or '?'}, a team with {most} games); waiting for this season's")
        return
    if len(rows) < 300:
        sys.exit(f"only {len(rows)} teams read from {source}; leaving the saved NET list alone")

    out = {"updated": now.isoformat(timespec="minutes"), "through": through, "source": source,
           "teams": rows, "unmatched": unmatched}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    old = json.loads(OUT.read_text()) if OUT.exists() else {}
    if old.get("teams") == rows and old.get("through") == through:
        print("NET unchanged"); return
    OUT.write_text(json.dumps(out, separators=(",", ":")))
    print(f"saved {len(rows)} teams from {source}; through {through or '?'}; unmatched: {unmatched}")

if __name__ == "__main__":
    main()
