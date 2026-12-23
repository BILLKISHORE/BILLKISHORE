#!/usr/bin/env python3
"""Mochi, for a GitHub profile.

A small round creature who sits beside your name. He has no mouth: his color and the shape of
his eyes say how he feels, and how he feels depends on your contribution graph. The moods run from
napping to thrilled and none of them is a bad one. He isn't a productivity thing: no score, no streaks.

  napping      nothing for four days or more     eyes shut, slow breath, z's
  daydreaming  nothing for two or three days     drifts about, looks around
  curious      a light day, today or yesterday   head tilted, a question mark
  focused      an ordinary day for you           narrowed eyes, reading along
  thrilled     one of your biggest days          squinting with joy, hopping

"Ordinary" and "biggest" are measured against your own last year, not fixed numbers.

When the card loads he makes an entrance, once, in about two seconds, and each mood has its own:

  napping      none: your name is already there and he sleeps through it
  daydreaming  drifts past and the letters fade in behind him (after a busy week, he writes it)
  curious      your name is already there; he goes along it with a magnifying glass
  focused      writes it: runs along it and the letters draw in behind him in his own color
  thrilled     bounces along it, the letters landing as he does

He is drawn as a neon sign: one glowing outline in his mood's color and two lit eyes, on GitHub's own
page color so the card sits flat in a profile. In light mode the color is deepened and the glow is off.

Based on Mochi by Soham Daga (https://github.com/sohamd22/mochi-github, MIT, see LICENSE), restyled.

This writes mochi-light.svg and mochi-dark.svg. They animate with CSS only, with the font
inlined and no scripts, so GitHub shows them as plain images. Readers who ask for reduced
motion get him standing still. Standard library only.

  python3 card.py --user you                    draw from your public contribution graph
  python3 card.py --user you --mood thrilled    try out a mood
  python3 card.py days.json --name "You"        draw from a saved {"2026-12-19": 4, ...} file
  python3 card.py --user you --logo logo.svg    put a logo before the place you work (add --color "#2a6df4"
                                                to give it a color)
  python3 card.py --help                        everything else
"""
import argparse, base64, datetime as dt, html, json, math, os, re, sys, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))

# Each theme is GitHub's own page: `bg` and `border` match a profile's cards, `glow` is how far his outline
# glows (0 turns it off), `shadow` how dark the patch under him is, `chip` the scrap behind a logo (how
# strong its color is, and how far the logo itself is lightened).
THEMES = {
    "light": {"bg": "#ffffff", "ink": "#222021", "muted": "#656d76", "border": "#d0d7de", "shadow": 0.14, "glow": 0,
              "chip": (0.13, 0)},
    "dark": {"bg": "#0d1117", "ink": "#eeebe6", "muted": "#9a9894", "border": "#30363d", "shadow": 0.5, "glow": 7,
             "chip": (0.24, 0.33)},
}
DEEPEN = 0.38              # how far a neon color is darkened where there is no glow, so it reads on white
VIOLET, PINK, BLUE, TEAL, INDIGO = "#b79bff", "#ff6ec7", "#4cc9ff", "#39ffb6", "#8b9bff"

# his color, and the face (see face() for the numbers)
MOODS = {
    "napping": dict(skin=INDIGO, open=0.2, happy=0.3, wide=0.92, tilt=0.5),
    "daydreaming": dict(skin=VIOLET, happy=0.12),
    "curious": dict(skin=BLUE, wide=1.14, pupil=1.08, tilt=0.22),
    "focused": dict(skin=TEAL, wide=1.06, squash=0.58, pupil=0.9),
    "thrilled": dict(skin=PINK, happy=0.95, wide=1.04),
}

W, H = 830, 260
CX, CY = 660, 127          # where he is
K = 2.6                    # his size: he is drawn 2.6 times as large as in the app he comes from
R = 19.5 * K               # body radius
GROUND = CY + R + 13       # where his shadow lies
# letter widths in hundredths of an em, measured from the font, for the characters from " " to "~"
WIDTHS = [26, 24, 34, 70, 56, 75, 69, 17, 22, 22, 40, 56, 24, 33, 24, 42, 56, 56, 56, 56, 56, 56, 56, 56, 56, 56,
          24, 24, 56, 56, 56, 52, 87, 64, 60, 70, 68, 58, 56, 73, 68, 25, 55, 63, 50, 84, 68, 75, 55, 77, 60, 56,
          59, 66, 66, 96, 64, 60, 58, 26, 45, 26, 55, 40, 29, 54, 59, 52, 59, 54, 34, 51, 55, 23, 23, 53, 26, 83,
          55, 58, 59, 59, 41, 47, 35, 55, 52, 75, 52, 52, 47, 24, 26, 24, 56]
wide = lambda ch: 1.0 if ord(ch) > 0x2E7F else WIDTHS[ord(ch) - 32] / 100 if " " <= ch <= "~" else 0.55
TEXT_X = 44
ROOM = CX - R - 40 - TEXT_X  # how wide the words may be before they reach him
PEN = 0.66                 # his size while he is over at your name
# seconds: he sets off along your name, reaches its end, and is back in his spot
ENTRANCES = {"write": (0.2, 1.25, 2.0), "bounce": (0.2, 1.15, 1.9), "drift": (0.25, 1.5, 2.3), "peek": (0.3, 1.5, 2.3),
             "sleep": (0, 0, 0)}


# ------------------------------------------------------------------ data
def from_api(user, token):
    """Inside a GitHub Action: the GraphQL API."""
    query = ("query($login:String!,$from:DateTime!){user(login:$login){name contributionsCollection{contributionCalendar"
             "{weeks{contributionDays{date contributionCount}}}}"
             "week:contributionsCollection(from:$from){totalPullRequestReviewContributions totalRepositoryContributions}}}")
    since = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=7)).strftime("%Y-%m-%dT%H:%M:%SZ")
    body = json.dumps({"query": query, "variables": {"login": user, "from": since}}).encode()
    req = urllib.request.Request("https://api.github.com/graphql", data=body,
                                 headers={"Authorization": "bearer " + token, "User-Agent": "mochi-github"})
    found = json.load(urllib.request.urlopen(req, timeout=30))["data"]["user"]
    weeks = found["contributionsCollection"]["contributionCalendar"]["weeks"]
    kinds = {"reviews": found["week"]["totalPullRequestReviewContributions"], "repos": found["week"]["totalRepositoryContributions"]}
    return {d["date"]: d["contributionCount"] for w in weeks for d in w["contributionDays"]}, kinds, found["name"]


def from_page(user):
    """Anywhere else: the public contribution graph, as the profile page shows it. It has the
    counts but not what kind of work they were, so the glasses and party hat stay away."""
    req = urllib.request.Request("https://github.com/users/%s/contributions" % user,
                                 headers={"User-Agent": "mochi-github"})
    page = urllib.request.urlopen(req, timeout=30).read().decode()
    cells = dict((i, d) for d, i in re.findall(
        r'data-date="(\d{4}-\d\d-\d\d)" id="(contribution-day-component-[\d-]+)"', page))
    days = {}
    for i, text in re.findall(r'<tool-tip[^>]*for="(contribution-day-component-[\d-]+)"[^>]*>([^<]*)</tool-tip>', page):
        if i in cells:
            m = re.match(r"\s*(\d[\d,]*)", text)
            days[cells[i]] = int(m.group(1).replace(",", "")) if m else 0
    return days


def load(path, user):
    """The last year of days, what kind of work the last week held, and the name on the profile."""
    kinds, name = {}, None
    if path:
        days = json.load(open(path))
    else:
        days = None
        if os.environ.get("GITHUB_TOKEN"):
            try:
                days, kinds, name = from_api(user, os.environ["GITHUB_TOKEN"])
            except Exception as e:
                print("the API did not answer (%s); reading the profile page instead" % e, file=sys.stderr)
        if days is None:
            days = from_page(user)
    if len(days) < 300:
        sys.exit("only %d days of contributions came back; leaving the card as it is" % len(days))
    return {dt.date.fromisoformat(k): v for k, v in days.items()}, kinds, name


def at(sorted_values, share):
    return sorted_values[min(len(sorted_values) - 1, int(len(sorted_values) * share))] if sorted_values else 0


def pretend(days, mood):
    """Trying a mood on: the same year, with its last few days rewritten so that they would cause it."""
    days, today = dict(days), max(days)
    active = sorted(v for v in days.values() if v)
    for i in range({"napping": 5, "daydreaming": 2}.get(mood, 0)):
        days[today - dt.timedelta(days=i)] = 0
    if mood in ("curious", "focused", "thrilled"):
        days[today] = {"curious": 1, "focused": max(at(active, 0.5), 1), "thrilled": max(at(active, 0.9), 2) * 2}[mood]
    return days


def read(days, mood=None):
    """What the graph says, and so how he feels."""
    today = max(days)
    back = lambda i: days.get(today - dt.timedelta(days=i), 0)
    gap = next((i for i in range(len(days)) if back(i)), 999)        # days since the last contribution
    count = back(gap) if gap < 999 else 0
    active = sorted(v for v in days.values() if v)
    usual, big = at(active, 0.5), max(at(active, 0.9), 2)
    mood = mood or ("napping" if gap >= 4 else "daydreaming" if gap >= 2 else
                    "thrilled" if count >= big else "focused" if count >= usual else "curious")
    week = sum(back(i) for i in range(7))
    ordered = [days[d] for d in sorted(days)]
    weeks = sorted(sum(ordered[i:i + 7]) for i in range(len(ordered) - 6))
    building = mood in ("focused", "thrilled") or (week > 0 and week >= at(weeks, 0.5))
    return {"mood": mood, "count": count, "when": "today" if gap == 0 else "yesterday", "week": week,
            "year": sum(days.values()), "building": building}


def says(s):
    """What he says, in a small pill beside him. Asleep, he says nothing."""
    c, when = s["count"], s["when"]
    return {"napping": None, "daydreaming": "quiet. nice.",
            "curious": "ooh. %d %s." % (c, when),
            "focused": "%d %s. shh." % (c, when),
            "thrilled": "%d %s! wow wow." % (c, when)}[s["mood"]]


# ------------------------------------------------------------------ drawing
def n(v):
    s = ("%.2f" % v).rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def mix(a, b, t):
    """One color, `t` of the way to another."""
    return "#" + "".join("%02x" % round(int(a[i:i + 2], 16) * (1 - t) + int(b[i:i + 2], 16) * t) for i in (1, 3, 5))


def shade(color, amount):
    """Towards white for a positive amount, towards black for a negative one."""
    to = 255 if amount >= 0 else 0
    return "#" + "".join("%02x" % round(int(color[i:i + 2], 16) + (to - int(color[i:i + 2], 16)) * abs(amount))
                         for i in (1, 3, 5))


def body(cx=CX, cy=CY):
    """His outline: a circle."""
    turn = lambda i: i / 72 * 2 * math.pi
    return "M" + "L".join("%s %s" % (n(cx + math.cos(turn(i)) * R), n(cy + math.sin(turn(i)) * R)) for i in range(72)) + "Z"


def face(m, color):
    """Two lit eyes and, for the moods that need them, brows. Each eye is one pill behind lids:
    `open` lowers the upper lid, `happy` raises the lower one into a squint."""
    open_, happy, wide = m.get("open", 1), m.get("happy", 0), m.get("wide", 1)
    pupil, squash = m.get("pupil", 1), m.get("squash", 1)
    w, h = 7.2 * wide * pupil * K, 9.2 * wide * pupil * squash * K
    spread, ey = 9.2 * max(0.85, wide) * K, CY - K
    out, clips = [], []
    for side in (-1, 1):
        ex, y = CX + side * spread, ey + (0.5 * K if side > 0 else 0)
        bottom = y + h / 2 - happy * h * 0.5
        show = max(1.5 * K, h - happy * h * 0.5 - (1 - min(open_, 1)) * h * 0.92)
        name = "lid%d" % (side + 1)
        clips.append('<clipPath id="%s"><rect x="%s" y="%s" width="%s" height="%s" rx="%s"/></clipPath>'
                     % (name, n(ex - w / 2 - 2), n(bottom - show), n(w + 4), n(show), n(1.2 if show < 6 else 0)))
        out.append('<g class="blink"><rect clip-path="url(#%s)" x="%s" y="%s" width="%s" height="%s" rx="%s" ry="%s" fill="%s"/></g>'
                   % (name, n(ex - w / 2), n(y - h / 2), n(w), n(h), n(w / 2), n(min(h / 2, w / 2)), color))
        if m.get("brow"):
            length, by = w * 1.35, y - h / 2 - 2.6 * K - m.get("brow_lift", 0) * K
            dy = m.get("brow_angle", 0) * length * 0.5
            out.append('<path d="M%s %sL%s %s" stroke="%s" stroke-opacity="%s" stroke-width="%s" stroke-linecap="round"/>'
                       % (n(ex - side * length / 2), n(by + dy), n(ex + side * length / 2), n(by - dy), color,
                          n(m["brow"]), n(2.3 * K)))
    turn = -math.degrees(m.get("tilt", 0) * 0.35)
    return "".join(clips), '<g transform="rotate(%s %s %s)"><g class="look">%s</g></g>' % (n(turn), CX, n(ey), "".join(out))


def extras(mood, t):
    """What floats near him: z's when he naps, a question mark when he is curious, and
    small shapes popping out when he lands a hop. The z's and the question mark say where their
    own middle is, because Safari doesn't work it out for text."""
    top = CY - R
    if mood == "napping":
        return ('<g transform="rotate(-10 %s %s)">%s</g>' % (n(CX + R * 0.62), n(top), "".join(
            '<text class="z z%d" x="%s" y="%s" font-size="%s" font-weight="650" fill="%s" style="transform-origin:%spx %spx">z</text>'
            % (i, n(CX + R * 0.62 + i * 5), n(top + 4), n(18 + i * 6), t["muted"],
               n(CX + R * 0.62 + i * 5 + (18 + i * 6) * 0.26), n(top + 4 - (18 + i * 6) * 0.25)) for i in range(3))))
    if mood == "curious":
        return ('<text class="q" x="%s" y="%s" font-size="30" font-weight="700" fill="%s" style="transform-origin:%spx %spx">?</text>'
                % (n(CX + R * 0.78), n(top + 2), t["ink"], n(CX + R * 0.78 + 7.5), n(top + 2 - 10.5)))
    if mood == "thrilled":
        shapes = ['<circle r="7"/>', '<path d="M0 -8L7.5 5.5L-7.5 5.5Z"/>', '<rect x="-6" y="-6" width="12" height="12"/>',
                  '<path d="M0 -8L8 0L0 8L-8 0Z"/>', '<circle r="5.5"/>', '<path d="M0 -7L6.5 5L-6.5 5Z"/>']
        spots = [(-148, VIOLET), (-112, BLUE), (-66, PINK), (-28, VIOLET), (-172, PINK), (-6, BLUE)]
        out = []
        for i, (deg, color) in enumerate(spots):
            a = math.radians(deg)
            x, y = CX + math.cos(a) * (R + 10), CY + math.sin(a) * (R + 10)
            out.append('<g transform="translate(%s %s)"><g class="pop p%d" style="--x:%spx;--y:%spx" fill="none" stroke="%s" stroke-width="2.4" stroke-linejoin="round">%s</g></g>'
                       % (n(x), n(y), i % 2, n(math.cos(a) * 46), n(math.sin(a) * 46), color, shapes[i]))
        return "".join(out)
    return ""


def entrance(s):
    """Which entrance he makes."""
    if s["mood"] == "napping":
        return "sleep"
    if s["mood"] == "thrilled":
        return "bounce"
    if s["mood"] == "curious":
        return "peek"
    return "write" if s["mood"] == "focused" or s["building"] else "drift"


def enter(kind, t, skin, text, size, base):
    """His entrance when the card loads. Returns its CSS, the name (whole, or letter by letter so
    each can arrive as he passes), and the magnifying glass if he has one."""
    start, end, home = ENTRANCES[kind]
    words = ('<text%%s x="%d" y="%d" font-size="%d" font-weight="650" fill="%s"%%s style="letter-spacing:-.04em">%%s</text>'
             % (TEXT_X, base, size, t["ink"]))
    whole = words % ("", "", html.escape(text))
    if kind == "sleep":
        return "", whole, ""
    x, centers = TEXT_X, []
    for ch in text:
        w = (wide(ch) - 0.04) * size                # the name is set .04em tight
        centers.append(x + w / 2)
        x += w
    left, right, y = centers[0] - 6, centers[-1] + 16, base - size * 0.36
    at = lambda sec: n(sec / home * 100)
    spot = lambda px, py, size: "transform:translate(%spx,%spx) scale(%s)" % (n(px - CX), n(py - CY), n(size))
    css, glass = "", ""
    if kind == "peek":                       # the glass goes along the name; he leans over it from above
        r, big, dx, dy = 27, 1.5, 58, -45
        left, right = centers[0] + 2, centers[-1] + 4
        ax, ay = left + dx, y + dy            # where he is, as the glass starts out
        lean = math.hypot(dx, dy)
        hx, hy = dx / lean, dy / lean         # its handle points at him and ends behind him
        css = (".lens{animation:sweep %ss %ss both linear}@keyframes sweep{to{transform:translateX(%spx)}}"
               ".mag{animation:mag %ss %ss both linear}@keyframes mag{to{transform:translateX(%spx)}}"
               ".glass{opacity:0;transform-origin:%spx %spx;animation:glass %ss both ease-out}"
               "@keyframes glass{0%%{opacity:0;transform:scale(.4)}%s%%,%s%%{opacity:1;transform:scale(1)}%s%%,100%%{opacity:0;transform:scale(.4)}}"
               % (n(end - start), n(start), n(right - left), n(end - start), n(start), n(-big * (right - left)),
                  n(left), n(y), n(home), at(start * 0.6), at(end + 0.12), at(end + 0.4)))
        ring = '<circle cx="%s" cy="%s" r="%%s" %%s/>' % (n(left), n(y))
        glass = ('<clipPath id="glass">%s</clipPath><g class="lens"><g class="glass">'
                 '<path d="M%s %sL%s %s" stroke="%s" stroke-width="6" stroke-linecap="round"/>%s%s'
                 '<g clip-path="url(#glass)"><g class="mag"><g transform="translate(%s %s) scale(%s)">%s</g></g></g>%s'
                 '<path d="M%s %sA%s %s 0 0 1 %s %s" fill="none" stroke="#fff" stroke-opacity=".55" stroke-width="2.4" stroke-linecap="round"/></g></g>'
                 % (ring % (r - 1, ""), n(left + hx * r), n(y + hy * r), n(left + hx * (r + 30)), n(y + hy * (r + 30)), skin,
                    ring % (r, 'fill="%s"' % t["bg"]), ring % (r, 'fill="%s" fill-opacity=".14"' % skin),
                    n(left * (1 - big)), n(y * (1 - big)), n(big), whole,
                    ring % (r, 'fill="none" stroke="%s" stroke-width="3.2"' % skin),
                    n(left - r * 0.62), n(y - r * 0.3), n(r * 0.7), n(r * 0.7), n(left - r * 0.2), n(y - r * 0.66)))
        frames = ["0%%,%s%%{%s}" % (at(start), spot(ax, ay, PEN)), "%s%%{%s}" % (at(end), spot(right + dx, ay, PEN))]
        last, name = (right + dx, ay), whole
    else:
        # how he moves along it: a pen's small up and down, four hops, or one slow wave
        steps = {"write": [0 if i == 8 else (4 if i % 2 else -4) for i in range(1, 9)],
                 "bounce": [-28 * (0, 0.75, 1, 0.75)[i % 4] for i in range(1, 17)],
                 "drift": [-4 - 8 * math.sin(i / 12 * 3 * math.pi) for i in range(1, 13)]}[kind]
        frames = ["0%%,%s%%{%s}" % (at(start), spot(left, y + (-4 if kind == "drift" else 0), PEN))]
        for i, lift in enumerate(steps, 1):
            frames.append("%s%%{%s}" % (at(start + (end - start) * i / len(steps)),
                                         spot(left + (right - left) * i / len(steps), y + lift, PEN)))
        last = (right, y + steps[-1])
        written = [start + (c - left) / (right - left) * (end - start) for c in centers]
        letters = "".join('<tspan style="animation-delay:%ss">%s</tspan>' % (n(when), html.escape(ch)) for ch, when in zip(text, written))
        if kind == "drift":                  # the letters come up softly; nobody is writing
            css = ".name tspan{animation:fade .9s both ease-out}@keyframes fade{from{fill-opacity:0}}"
            name = words % (' class="name"', "", letters)
        else:                                # each letter is drawn as an outline in his color, then fills
            css = (".name tspan{stroke-width:1.7;stroke-linejoin:round;stroke-dasharray:400;stroke-opacity:0;animation:ink %ss both ease-out}"
                   "@keyframes ink{0%%{stroke-dashoffset:400;fill-opacity:0;stroke-opacity:1}60%%{stroke-dashoffset:0;fill-opacity:0;stroke-opacity:1}"
                   "100%%{stroke-dashoffset:0;fill-opacity:1;stroke-opacity:0}}" % (0.75 if kind == "write" else 0.55))
            name = words % (' class="name"', ' stroke="%s"' % skin, letters)
    frames.append("%s%%{%s;animation-timing-function:ease-in-out}" % (at(end + 0.12), spot(last[0], last[1], PEN)))
    frames.append("%s%%{%s;animation-timing-function:ease-in-out}"
                  % (at((end + 0.12 + home) / 2), spot((last[0] + CX) / 2, min(last[1], CY) - 14, (PEN + 1) / 2)))
    frames.append("100%{transform:translate(0,0) scale(1)}")
    css += (".go{transform-origin:%spx %spx;animation:go %ss both linear}@keyframes go{%s}"
            % (n(CX), n(CY), n(home), "".join(frames)))
    return css, name, glass


def bubble(text, color, bg):
    """What he says, in an outlined pill in his color."""
    if not text:
        return ""
    w = len(text) * 7.7 + 30
    x, y = CX - R * 0.95 - w, CY - R - 30
    return ('<g class="say" style="transform-origin:%spx %spx"><rect x="%s" y="%s" width="%s" height="32" rx="16" fill="%s" stroke="%s" stroke-width="1.5"/>'
            '<text x="%s" y="%s" text-anchor="middle" font-size="15" font-weight="650" fill="%s">%s</text></g>'
            % (n(x + w), n(y + 32), n(x), n(y), n(w), bg, color, n(x + w / 2), n(y + 21), color, text))


# how each mood moves. `hop` carries him, `breathe` is inside it, `look` moves his eyes.
MOTION = {
    "napping": """
.breathe{animation:doze 4.4s infinite alternate ease-in-out}
@keyframes doze{from{transform:translateY(-3px) scale(.98,1.03)}to{transform:translateY(4px) scale(1.022,.97)}}
.blink,.look{animation:none}
.z{animation:z 4.5s infinite linear}.z1{animation-delay:-1.5s}.z2{animation-delay:-3s}
@keyframes z{0%{transform:translate(0,0) scale(.7);opacity:0}15%{opacity:.85}100%{transform:translate(34px,-62px) scale(1.25);opacity:0}}
""",
    "daydreaming": """
.hop{animation:drift 14s infinite ease-in-out}
@keyframes drift{0%,100%{transform:translate(0,0)}25%{transform:translate(9px,-8px)}50%{transform:translate(-7px,-3px)}75%{transform:translate(4px,5px)}}
.look{animation:wander 12s infinite ease-in-out}
@keyframes wander{0%,14%,56%,66%,100%{transform:translate(0,0)}20%,40%{transform:translate(-4px,-3.5px)}46%,52%{transform:translate(-5px,1px)}72%,90%{transform:translate(4.5px,-3px)}}
""",
    "curious": """
.hop{animation:tilt 7s infinite ease-in-out}
@keyframes tilt{0%,100%{transform:rotate(0)}12%,40%{transform:rotate(-9deg)}52%,82%{transform:rotate(7deg)}}
.look{animation:peek 7s infinite ease-in-out}
@keyframes peek{0%,100%{transform:translate(0,0)}12%,40%{transform:translate(-5px,1px)}52%,82%{transform:translate(4px,-2px)}}
.q{animation:q 7s infinite ease-in-out}
@keyframes q{0%,100%{transform:translate(0,0) rotate(8deg)}12%,40%{transform:translate(-20px,7px) rotate(-10deg)}52%,82%{transform:translate(8px,2px) rotate(14deg)}}
""",
    "focused": """
.look{animation:scan 3.4s infinite linear}
@keyframes scan{0%{transform:translate(-5px,2px)}84%{transform:translate(5px,2px)}92%,100%{transform:translate(-5px,2px)}}
""",
    "thrilled": """
.hop{animation:hop 3.4s infinite}
@keyframes hop{0%,60%,100%{transform:translateY(0) scale(1)}6%{transform:translateY(0) scale(1.07,.92);animation-timing-function:ease-out}16%{transform:translateY(-32px) scale(.95,1.07);animation-timing-function:ease-in}26%{transform:translateY(0) scale(1.09,.9)}32%{transform:translateY(0) scale(1)}38%{transform:translateY(0) scale(1.05,.94);animation-timing-function:ease-out}46%{transform:translateY(-19px) scale(.97,1.04);animation-timing-function:ease-in}54%{transform:translateY(0) scale(1.06,.93)}}
.shadow{animation:shadow 3.4s infinite}
@keyframes shadow{0%,6%,26%,38%,54%,100%{transform:scale(1);opacity:1}16%{transform:scale(.7);opacity:.55}46%{transform:scale(.82);opacity:.7}}
.pop{opacity:0;animation:pop 3.4s infinite ease-out}.p1{animation-name:pop2}
@keyframes pop{0%,25%{transform:translate(0,0) scale(.75);opacity:0}28%{opacity:1}40%{opacity:1}52%,100%{transform:translate(var(--x),var(--y)) scale(1) rotate(50deg);opacity:0}}
@keyframes pop2{0%,53%{transform:translate(0,0) scale(.75);opacity:0}56%{opacity:1}68%{opacity:1}80%,100%{transform:translate(var(--x),var(--y)) scale(1) rotate(-50deg);opacity:0}}
""",
}
SHARED = """
text{font-family:HG,ui-sans-serif,system-ui,sans-serif;letter-spacing:-.01em}
.hop{transform-origin:@CX@px @GROUND@px}.breathe{transform-origin:@CX@px @CY@px;animation:breathe 2.73s infinite alternate ease-in-out}
@keyframes breathe{from{transform:translateY(-3.5px) scale(.986,1.018)}to{transform:translateY(3.5px) scale(1.014,.982)}}
.blink,.pop,.shadow{transform-box:fill-box;transform-origin:center}
.blink{animation:blink 7s infinite}
@keyframes blink{0%,41%,45%,88%,92%,96%,100%{transform:scaleY(1)}43%,90%,94%{transform:scaleY(.08)}}
.look{animation:look 11s infinite ease-in-out}
@keyframes look{0%,20%,52%,70%,94%,100%{transform:translate(0,0)}25%,47%{transform:translate(-5px,1.5px)}75%,89%{transform:translate(4px,-2px)}}
.say{animation:say .55s @HOME@s both cubic-bezier(.3,1.6,.5,1)}
@keyframes say{from{transform:scale(.5);opacity:0}}
@MOOD@
.hop,.pop,.shadow,.q{animation-delay:@HOME@s}
@media (prefers-reduced-motion:reduce){*{animation:none!important}.z{opacity:.7}.z1{transform:translate(12px,-22px)}.z2{transform:translate(24px,-44px)}}
"""


def fit(text, size, least=11, more=0):
    """The font size at which `text`, and `more` ems beside it, stay clear of him."""
    return max(least, min(size, int(ROOM / max(sum(map(wide, text)) + more, 1))))


def logo(path):
    """A logo file, ready to draw again inside the card: its opening tag without a place or size,
    the rest of it, and its width over its height."""
    svg = open(path, encoding="utf-8").read()
    root = re.search(r"<svg\b[^>]*>", svg)
    if not root or "</svg>" not in svg:
        sys.exit("%s is not an SVG file" % path)
    tag = root.group(0)
    box = re.search(r'\sviewBox\s*=\s*["\']([^"\']+)', tag)
    size = [re.search(r'\s%s\s*=\s*["\']([\d.]+)' % side, tag) for side in ("width", "height")]
    if not (box or all(size)):
        sys.exit("%s needs a viewBox" % path)
    w, h = [float(v) for v in box.group(1).replace(",", " ").split()[2:]] if box else [float(v.group(1)) for v in size]
    tag = re.sub(r'\s(?:x|y|width|height|color)\s*=\s*("[^"]*"|\'[^\']*\')', "", tag)
    if not box:
        tag = tag.replace("<svg", '<svg viewBox="0 0 %s %s"' % (n(w), n(h)), 1)
    return tag, svg[root.end():svg.rindex("</svg>") + 6], w / h


CHIP = 0.8, 0.53, 0.35      # in ems: the logo's height, the room at each end of the scrap, the gap after the logo


def chip(place, mark, color, x, y, size, t):
    """Where you work, on a scrap of paper in its own color: its logo, then its name. A logo drawn
    in currentColor takes the color too. The name is held to its measured width so the scrap always fits."""
    tag, rest, shape = mark
    tall, pad, gap = (v * size for v in CHIP)
    across, name = tall * shape, sum(map(wide, place)) * size
    strength, lighter = t["chip"]
    return "".join([
        '<rect x="%s" y="%s" width="%s" height="%s" rx="%s" fill="%s" opacity="%s"/>'
        % (n(x), n(y - size * 1.12), n(pad + across + gap + name + pad), n(size * 1.6), n(size * 0.47), color, n(strength)),
        tag.replace("<svg", '<svg x="%s" y="%s" width="%s" height="%s" color="%s"'
                    % (n(x + pad), n(y - tall + size * 0.07), n(across), n(tall), mix(color, "#ffffff", lighter)), 1) + rest,
        '<text x="%s" y="%d" font-size="%d" font-weight="650" fill="%s" textLength="%s">%s</text>'
        % (n(x + pad + across + gap), y, size, t["ink"], n(name), html.escape(place)),
    ])


def paints(t):
    """The two filters the card needs: the glow of his outline, where the theme has one, and the blur of the patch under him."""
    glow = ('<filter id="glow" x="-60%%" y="-60%%" width="220%%" height="220%%"><feGaussianBlur stdDeviation="%s" result="b"/>'
            '<feMerge><feMergeNode in="b"/><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>' % n(t["glow"]))
    floor = ('<filter id="floor" filterUnits="userSpaceOnUse" x="%s" y="%s" width="%s" height="60"><feGaussianBlur stdDeviation="4"/></filter>'
             % (n(CX - R - 30), n(GROUND - 30), n(2 * R + 60)))
    return (glow if t["glow"] else "") + floor


def draw(s, theme, me):
    t, m = THEMES[theme], MOODS[s["mood"]]
    skin = m["skin"] if t["glow"] else shade(m["skin"], -DEEPEN)
    css = ("@font-face{font-family:HG;font-weight:400 700;src:url(data:font/woff2;base64,%s) format('woff2')}"
           % base64.b64encode(open(os.path.join(HERE, "HankenGrotesk.woff2"), "rb").read()).decode())
    kind = entrance(s)
    css += (SHARED.replace("@CX@", n(CX)).replace("@CY@", n(CY)).replace("@GROUND@", n(GROUND))
            .replace("@MOOD@", MOTION[s["mood"]]).replace("@HOME@", n(ENTRANCES[kind][2])))
    clips, eyes = face(m, skin)
    # the two smaller lines; whatever follows " at " in the first is set in bold, or on a scrap with its logo
    doing, _, place = me["role"].rpartition(" at ")
    doing += " at " if doing else ""
    mark = me.get("logo") if place else None
    lines = [(17, t["ink"], html.escape(doing.rstrip() if mark else doing) + ("" if mark else '<tspan font-weight="650">%s</tspan>' % html.escape(place)),
              me["role"], sum(CHIP) + CHIP[1] + CHIP[0] * (mark[2] - 1) if mark else 0),
             (15, t["muted"], html.escape(me["fields"]), me["fields"], 0)]
    lines = [l for l in lines if l[3]]
    base = 113 + (2 - len(lines)) * 12          # the name's baseline: lower when there is less under it
    scrap = ""
    if mark and lines[0][3] == me["role"]:
        size = fit(me["role"], 17, more=lines[0][4])
        scrap = chip(place, mark, me.get("color") or t["ink"], TEXT_X + 2 + sum(map(wide, doing)) * size, base + 41, size, t)
    arrive, name, glass = enter(kind, t, skin, me["name"], fit(me["name"], 48), base)
    css += arrive
    stats = (["%d this week" % s["week"]] if s["week"] else []) + ["%s this year" % format(s["year"], ",")]
    label = ("%s. %sA small round creature beside the words is %s; his mood follows recent commits."
             % (me["name"], "".join(l[3] + ". " for l in lines), s["mood"]))
    return "".join([
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" width="%d" height="%d" role="img" aria-label="%s">' % (W, H, W, H, html.escape(label)),
        "<style>%s</style>" % css,
        "<defs>", paints(t), clips, "</defs>",
        # the card: GitHub's page color and a thin border
        '<rect x=".5" y=".5" width="%s" height="%s" rx="13.5" fill="%s" stroke="%s"/>' % (W - 1, H - 1, t["bg"], t["border"]),
        # the words
        name,
        "".join('<text x="%d" y="%d" font-size="%d" fill="%s">%s</text>' % (TEXT_X + 2, base + 41 + i * 25, fit(plain, size, more=more), color, marked)
                for i, (size, color, marked, plain, more) in enumerate(lines)),
        scrap,
        # the numbers he is reacting to sit under him
        '<text x="%s" y="%s" text-anchor="middle" font-size="13" fill="%s" fill-opacity=".8" style="font-variant-numeric:tabular-nums">%s</text>'
        % (n(CX), n(GROUND + 30), t["ink"], '<tspan dx="7" fill-opacity=".6">·</tspan><tspan dx="7">'.join(stats) + "</tspan>" * (len(stats) - 1)),
        glass,                                                          # under him, so its handle ends behind him
        # him
        '<g class="go"><g filter="url(#floor)"><ellipse class="shadow" cx="%s" cy="%s" rx="%s" ry="5.5" fill="#1c0d06" fill-opacity="%s"/></g>'
        % (n(CX - 5), n(GROUND + 2), n(R * 0.78), n(t["shadow"])),
        '<g class="hop"><g class="breathe">',
        '<path d="%s" fill="%s" stroke="%s" stroke-width="3.5" stroke-linejoin="round"%s/>'
        % (body(), t["bg"], skin, ' filter="url(#glow)"' if t["glow"] else ""),
        eyes,
        "</g></g>", extras(s["mood"], t), "</g>",
        bubble(says(s), skin, t["bg"]),
        "</svg>",
    ])


def main():
    p = argparse.ArgumentParser(description="Draw Mochi from a GitHub contribution graph.")
    p.add_argument("days", nargs="?", help='a saved {"2026-12-19": 4, ...} file, to use instead of asking GitHub')
    p.add_argument("--user", default=os.environ.get("GITHUB_REPOSITORY_OWNER"), help="whose graph to read")
    p.add_argument("--name", help="the big line (defaults to the name on your profile)")
    p.add_argument("--role", default="", help='the second line; anything after " at " is bold')
    p.add_argument("--fields", default="", help="the third line, in gray")
    p.add_argument("--logo", help="an SVG logo to put before the bold part of the second line")
    p.add_argument("--color", help="the logo's color, like #2a6df4 (defaults to the color of the words)")
    p.add_argument("--mood", choices=list(MOODS), help="try out a mood")
    p.add_argument("--out", default=".", help="the folder to write to")
    a = p.parse_args()
    if not (a.days or a.user):
        p.error("say whose graph to read: --user you")
    days, _, name = load(a.days, a.user)
    if a.color and not re.fullmatch(r"#[0-9a-fA-F]{6}", a.color):
        p.error("--color looks like #2a6df4")
    me = {"name": a.name or name or a.user or "", "role": a.role.strip(), "fields": a.fields.strip(),
          "logo": logo(a.logo) if a.logo else None, "color": a.color}
    s = read(pretend(days, a.mood) if a.mood else days, a.mood)
    os.makedirs(a.out, exist_ok=True)
    for theme in THEMES:
        with open(os.path.join(a.out, "mochi-%s.svg" % theme), "w") as f:
            f.write(draw(s, theme, me))
    print("drew him: %s (%d this week, %s this year)" % (s["mood"], s["week"], format(s["year"], ",")))


if __name__ == "__main__":
    main()
