"""drawings.py: the drawings of the six problem pages, as lifelines in time.

Each drawing is described once (lanes, events, captions) and drawn in two forms: wide (1200 units) and phone (400 units).
inline() gives both for a page, which has the font and the styles already. compose(standalone=True) gives one that stands alone,
for make_previews.py.
"""
import base64
import html
import os
import re
import textwrap

HERE = os.path.dirname(os.path.abspath(__file__))
TAPE = ('<pattern id="tape" patternUnits="userSpaceOnUse" width="5" height="5" patternTransform="rotate(45)">'
        '<rect width="5" height="5" fill="#ffd500"/><rect width="2" height="5" fill="#14171a"/></pattern>'
        '<pattern id="tapel" patternUnits="userSpaceOnUse" width="5" height="5" patternTransform="rotate(45)">'
        '<rect width="5" height="5" fill="#fff"/><rect width="1.1" height="5" fill="#ffd500"/></pattern>')
# styles of a figure; the same rules are in look/site.css for the inline copies
FIG_CSS = """
.d path,.d line,.d circle.thin,.d circle.ghost{fill:none}
.d text{font:15px Barlow,system-ui,-apple-system,"Segoe UI",Roboto,Arial,sans-serif;fill:#5d6468}
.d.figp text{font-size:14px}
.d .ln{stroke:#14171a;stroke-width:2}
.d .badedge{display:none}
.d .bad{stroke:#e2390d;stroke-width:3.6}
.d .fbad{fill:#e2390d}
.d .thin{stroke:#14171a;stroke-width:1.2}
.d .ghost{stroke:#8d9498;stroke-width:1.2;stroke-dasharray:1.2 4;stroke-linecap:round}
.d .guide{stroke:#c3c8ca;stroke-width:1;stroke-dasharray:1 4;stroke-linecap:round}
.d .lim{stroke:#14171a;stroke-width:1;stroke-dasharray:3 3}
.d .x{stroke:#14171a;stroke-width:1.8}
.d .cap{stroke:#14171a;stroke-width:2.6}
.d .axis{stroke:#aeb4b7;stroke-width:1}
.d .fi{fill:#14171a} .d .fs{fill:#aeb4b7}
.d .fdot{fill:#e2390d}
.d .band{fill:#f1f3f3}
.d .hole{fill:none;stroke:#e2390d;stroke-width:1.3;stroke-dasharray:3 3}
.d .paper{fill:#fff}
.d .file{fill:#fff;stroke:#14171a;stroke-width:1.2;stroke-linejoin:round}
.d text.ink{fill:#14171a}
.d text.b{fill:#14171a;font-weight:600}
.d text.num{fill:#fff;font-weight:600;font-size:12.5px;text-anchor:middle}
.d text.ax{font:12px "IBM Plex Mono",ui-monospace,Menlo,Consolas,monospace;letter-spacing:.08em;fill:#666d71}
.d text.mono{font:12.5px "IBM Plex Mono",ui-monospace,Menlo,Consolas,monospace;fill:#14171a}
.d text.h{fill:#14171a;font-weight:600;font-size:17px}
.d.figp text.ax,.d.figp text.num,.d.figp text.mono{font-size:14px}
"""
# the switch: these rules after FIG_CSS turn the vermilion mark into tape
TAPE_CSS = """
.d .badedge{display:inline;stroke:#14171a;stroke-width:7}
.d .bad{stroke:url(#tape);stroke-width:5.4}
.d .fbad{fill:#14171a}
.d .fdot{fill:#ffd500;stroke:#14171a;stroke-width:1.2}
.d .hole{fill:url(#tapel);stroke:#14171a;stroke-width:1.1;stroke-dasharray:3 3}
"""


def esc(s):
    return html.escape(s, quote=False)


class Fig:
    """One panel: lanes over a time axis, numbered events, captions."""
    dot, al, ah, xs, capm = 4, 11, 5.2, 5.6, 8.5

    def __init__(self, form, lanes, events, captions, top=0, heading=None, note=None):
        self.form, self.lanes, self.events, self.captions = form, lanes, events, captions
        self.heading, self.note = heading, note
        self.wide = form == "wide"
        self.W = 1200 if self.wide else 400
        self.x0, self.dx = (190, 240) if self.wide else (16, 91)
        self.gap = 46 if self.wide else 52
        self.rail = (30 if heading else 0) + 16
        self.y0 = self.rail + 34 + top + (0 if self.wide else 14)
        self.o = []

    def X(self, t):
        return round(self.x0 + t * self.dx, 1)

    def Y(self, i):
        return self.y0 + i * self.gap

    def add(self, s):
        self.o.append(s)

    # ---- marks
    def seg(self, i, t1, t2, start=True, end=None):
        x1, x2, y = self.X(t1), self.X(t2), self.Y(i)
        self.add('<path class="ln" d="M%g %gH%g"/>' % (x1, y, x2))
        if start:
            self.add('<circle class="fi" cx="%g" cy="%g" r="%g"/>' % (x1, y, self.dot))
        if end == "arrow":
            self.add(self.arrow(x2, y))
        elif end == "cap":
            self.add('<path class="cap" d="M%g %gV%g"/>' % (x2, y - self.capm, y + self.capm))
        elif end == "x":
            self.cross(i, None, x2 + 13)

    def arrow(self, x, y):
        return '<path class="fi" d="M%g %g %g %g %g %gz"/>' % (x, y - self.ah, x + self.al, y, x, y + self.ah)

    def cross(self, i, t, x=None):
        x = self.X(t) if x is None else x
        y, s = self.Y(i), self.xs
        self.add('<path class="x" d="M%g %gl%g %gM%g %gl%g %g"/>' % (x - s, y - s, 2 * s, 2 * s, x + s, y - s, -2 * s, 2 * s))

    def bad(self, i, t1, t2, arrow=True, start=False):
        x1, x2, y = self.X(t1), self.X(t2), self.Y(i)
        self.add('<path class="badedge" d="M%g %gH%g"/><path class="bad" d="M%g %gH%g"/>' % (x1, y, x2, x1 + .8, y, x2 - .8))
        if start:
            self.add('<circle class="fbad" cx="%g" cy="%g" r="%g"/>' % (x1, y, self.dot))
        if arrow:
            self.add(self.arrow(x2 + 1.5, y).replace('class="fi"', 'class="fbad"'))

    def spawn(self, i, t, j, t2):
        x, y1, x2, y2 = self.X(t), self.Y(i) + 2, self.X(t2), self.Y(j)
        self.add('<path class="thin" d="M%g %gC%g %g %g %g %g %g"/>' % (x, y1, x, y1 + (y2 - y1) * .75, x + (x2 - x) * .15, y2, x2, y2))

    def ghost(self, i, t1, t2):
        self.add('<path class="ghost" d="M%g %gH%g"/>' % (self.X(t1), self.Y(i), self.X(t2)))

    def vline(self, t, i1, i2, label=None, cls="lim"):
        x = self.X(t)
        self.add('<path class="%s" d="M%g %gV%g"/>' % (cls, x, self.Y(i1) - 16, self.Y(i2) + 16))
        if label:
            self.add('<text x="%g" y="%g">%s</text>' % (x + 6, self.Y(i2) + 30, esc(label)))
            self.vlabel = True

    def dbl(self, i, t1, t2):
        """Something kept on disk: a small page and a double hairline that goes on."""
        x1, x2, y = self.X(t1), self.X(t2), self.Y(i)
        self.add('<path class="thin" d="M%g %gH%gM%g %gH%g"/>' % (x1 + 8, y - 2.6, x2, x1 + 8, y + 2.6, x2))
        self.add('<path class="file" d="M%g %gh8l5 5v13h-13z"/>' % (x1 - 6, y - 9))

    def arrowv(self, t, i1, i2, dot_at=None):
        x, down = self.X(t), i2 > i1
        y1 = self.Y(i1) + (4 if down else -4)
        y2 = self.Y(i2) + (-9 if down else 9)
        self.add('<path class="thin" d="M%g %gV%g"/>' % (x, y1, y2))
        tip = y2 + (7 if down else -7)
        self.add('<path class="fi" d="M%g %g %g %g %g %gz"/>' % (x - 4, y2, x, tip, x + 4, y2))
        if dot_at is not None:
            self.add('<circle class="fi" cx="%g" cy="%g" r="3"/>' % (x, self.Y(dot_at)))

    def text(self, i, t, s, dy=-10, cls="", dx=0):
        self.add('<text%s x="%g" y="%g">%s</text>' % (' class="%s"' % cls if cls else "", self.X(t) + dx, self.Y(i) + dy, esc(s)))

    def clock(self, i, t, ghost=False):
        x, y = self.X(t), self.Y(i)
        if ghost:
            self.add('<circle class="paper" cx="%g" cy="%g" r="8"/><circle class="ghost" cx="%g" cy="%g" r="8"/>' % (x, y, x, y))
        else:
            self.add('<circle class="paper" cx="%g" cy="%g" r="8"/><circle class="thin" cx="%g" cy="%g" r="8"/>'
                     '<path class="thin" d="M%g %gV%gl3.500 2"/>' % (x, y, x, y, x, y - 4.5, y))

    def check(self, i, t, dy=-12):
        x, y = self.X(t), self.Y(i) + dy
        self.add('<path class="thin" d="M%g %gl4 4 7-8" style="stroke-width:1.8"/>' % (x - 5, y))

    # ---- the panel
    def render(self):
        n = len(self.lanes)
        o = []
        if self.heading:
            o.append('<text class="h" x="0" y="18">%s</text>' % esc(self.heading))
        last = self.Y(n - 1)
        # lane names
        for i, name in enumerate(self.lanes):
            if self.wide:
                o.append('<text class="ink" x="0" y="%g">%s</text>' % (self.Y(i) + 5, esc(name)))
        # numbered events: a badge on the rail and a dotted guide down through the lanes
        for k, t in enumerate(self.events, 1):
            x = self.X(t)
            o.append('<path class="guide" d="M%g %gV%g"/>' % (x, self.rail + 12, last + 14))
        body = "".join(self.o)
        for k, t in enumerate(self.events, 1):
            x = self.X(t)
            body += '<circle class="fi" cx="%g" cy="%g" r="10"/><text class="num" x="%g" y="%g">%d</text>' % (x, self.rail, x, self.rail + 4.5, k)
        o.append(body)
        if not self.wide:   # lane names above the lines, on a small ground so a branch line never runs through the letters
            for i, name in enumerate(self.lanes):
                o.append('<rect class="%s" x="%g" y="%g" width="%g" height="17"/><text class="ink" x="%g" y="%g">%s</text>'
                         % ("band" if i in getattr(self, "inband", ()) else "paper", self.X(0) - 3, self.Y(i) - 26, len(name) * 7.1 + 8,
                            self.X(0), self.Y(i) - 13, esc(name)))
        ay = last + (46 if getattr(self, "vlabel", False) else 30)
        xa, xb = self.X(0) - (0 if self.wide else 2), self.X(4.02)
        o.append('<path class="axis" d="M%g %gH%g"/><path class="fs" d="M%g %g %g %g %g %gz"/>' % (xa, ay, xb, xb, ay - 3, xb + 8, ay, xb, ay + 3))
        step = self.dx / 8
        o.append("".join('<path class="axis" d="M%g %gv%g"/>' % (xa + j * step, ay, -6 if j % 4 == 0 else -3) for j in range(0, 32)))
        o.append('<text class="ax" x="%g" y="%g">TIME</text>' % (xa, ay + 14))
        y = ay + 44
        # captions
        if self.wide:
            colw = self.W / max(4, len(self.captions)) if len(self.captions) != 3 else 400
            width = int((colw - 46) / 7.1)
            hmax = 0
            for k, (title, txt) in enumerate(self.captions, 1):
                x = (k - 1) * colw
                o.append('<circle class="fi" cx="%g" cy="%g" r="10"/><text class="num" x="%g" y="%g">%d</text>' % (x + 10, y, x + 10, y + 4.5, k))
                o.append('<text class="b" x="%g" y="%g">%s</text>' % (x + 30, y + 5, esc(title)))
                lines = textwrap.wrap(txt, width)
                for j, ln in enumerate(lines):
                    o.append('<text x="%g" y="%g">%s</text>' % (x + 30, y + 26 + j * 20, esc(ln)))
                hmax = max(hmax, 26 + len(lines) * 20)
            y += hmax + 6
        else:
            for k, (title, txt) in enumerate(self.captions, 1):
                o.append('<circle class="fi" cx="10" cy="%g" r="10"/><text class="num" x="10" y="%g">%d</text>' % (y, y + 4.5, k))
                o.append('<text class="b" x="30" y="%g">%s</text>' % (y + 5, esc(title)))
                lines = textwrap.wrap(txt, 50)
                for j, ln in enumerate(lines):
                    o.append('<text x="30" y="%g">%s</text>' % (y + 25 + j * 19, esc(ln)))
                y += 25 + len(lines) * 19 + 16
            y -= 6
        if self.note:
            title, txt, mono = self.note
            y += 14
            x = 0
            o.append('<path class="file" d="M%g %gh8l5 5v13h-13z"/>' % (x + 4, y - 10))
            o.append('<text class="b" x="30" y="%g">%s</text>' % (y + 5, esc(title)))
            o.append('<text x="30" y="%g">%s</text>' % (y + 26, esc(txt)))
            mx, my = (430, y + 5) if self.wide else (30, y + 50)
            for j, ln in enumerate(mono):
                o.append('<text class="mono" x="%g" y="%g">%s</text>' % (mx, my + j * 21, esc(ln)))
            y += (36 if self.wide else 50 + 21 * len(mono) - 8)
        return "".join(o), y + 6


def alt_of(panels):
    parts = []
    for p in panels:
        if p.heading:
            parts.append(p.heading + ".")
        for k, (title, txt) in enumerate(p.captions, 1):
            parts.append("%d. %s: %s." % (k, title, txt))
        if p.note:
            parts.append("%s %s" % (p.note[0] + ".", p.note[1]))
    return " ".join(parts)


def compose(panels, standalone=True, ident="f", mark="vermilion"):
    form = panels[0].form
    W = panels[0].W
    y, body = 0, ""
    for p in panels:
        b, h = p.render()
        body += '<g transform="translate(0 %g)">%s</g>' % (y, b)
        y += h + (26 if len(panels) > 1 else 0)
    H = int(y - (26 if len(panels) > 1 else 0)) + 4
    alt = alt_of(panels)
    cls = "d fig" if form == "wide" else "d fig figp"
    if standalone:
        head = '<defs>%s</defs><style>%s%s%s</style>' % (TAPE if mark == "tape" else "", font_css(), FIG_CSS, TAPE_CSS if mark == "tape" else "")
        return ('<svg xmlns="http://www.w3.org/2000/svg" class="%s" viewBox="0 0 %d %d" width="%d" height="%d" role="img" aria-labelledby="t">'
                '<title id="t">%s</title>%s%s</svg>\n' % (cls, W, H, W, H, esc(alt), head, body)), W, H, alt
    return ('<svg class="%s %s" viewBox="0 0 %d %d" role="img" aria-labelledby="%s"><title id="%s">%s</title>%s</svg>'
            % (cls, "is-" + form, W, H, ident, ident, esc(alt), body)), W, H, alt


_font = None


def font_css():
    global _font
    if _font is None:
        out = ""
        for w, fn in (("400", "barlow-400.woff2"), ("600", "barlow-600.woff2")):
            b = base64.b64encode(open(os.path.join(HERE, "look", "fonts", fn), "rb").read()).decode()
            out += '@font-face{font-family:Barlow;font-weight:%s;src:url(data:font/woff2;base64,%s) format("woff2")}' % (w, b)
        _font = out
    return _font


# ------------------------------------------------------------------ the eleven drawings
E4 = [0.5, 1.5, 2.5, 3.5]


def time_problem(form):
    a = Fig(form, ["Parent process", "Command"], [0.5, 1.7, 3.0],
            [("Parent process", "timer: stop after 30 s"), ("Command", "running"), ("Stopped", "by the timer")], heading="Normal")
    a.seg(0, 0.15, 3.9, end="arrow")
    a.spawn(0, 0.5, 1, 0.66)
    a.seg(1, 0.66, 3.0, end="cap")
    a.arrowv(3.0, 0, 1)
    a.clock(0, 3.0)
    b = Fig(form, ["Parent process", "Command"], [1.1, 1.9, 3.5],
            [("Killed", "the timer died with it"), ("Command", "running"), ("Still running", "nobody counts the time")],
            heading="The parent process is killed")
    b.seg(0, 0.15, 1.0)
    b.cross(0, 1.1)
    b.ghost(0, 1.22, 2.9)
    b.vline(3.0, 0, 1, cls="ghost")
    b.clock(0, 3.0, ghost=True)
    b.spawn(0, 0.5, 1, 0.66)
    b.bad(1, 3.0, 3.9)
    b.seg(1, 0.66, 3.0)
    return [a, b]


def time_fix(form):
    f = Fig(form, ["Supervisor", "Record on disk", "Worker", "Command"], [0.5, 1.6, 2.0, 2.3],
            [("Worker", "starts a command and writes a record of it"), ("Worker is killed", "its timer is gone, the command still runs"),
             ("Supervisor", "checks twice a second, sees the dead worker"), ("Supervisor", "reads the record and stops the command")],
            note=("The record, a small file on disk", "It stays when the worker dies.",
                  ["command 4312, started 10:05:02", "worker 4310, started 10:05:01"]))
    f.seg(0, 0.15, 3.9, end="arrow")
    for j in range(1, 16):
        t = j * 0.25
        f.add('<path class="thin" d="M%g %gv7"/>' % (f.X(t), f.Y(0) + 3))
    f.dbl(1, 0.5, 3.9)
    f.seg(2, 0.15, 1.5)
    f.cross(2, 1.6)
    f.arrowv(0.5, 2, 1)
    f.text(1.5, 0.5, "writes", dy=5, dx=8)
    f.spawn(2, 0.3, 3, 0.42)
    f.seg(3, 0.42, 2.3, end="cap")
    f.arrowv(2.3, 0, 3, dot_at=1)
    f.text(1.5, 2.3, "reads", dy=5, dx=8)
    return [f]


def child_problem(form):
    f = Fig(form, ["Worker", "Server, own session", "New worker"], E4,
            [("Worker", "starts a server in its own session"), ("Time limit", "the system stops the worker and its group"),
             ("Retry", "a new worker starts the task again"), ("Old server", "still running next to the new worker")])
    f.vline(1.5, 0, 2, "time limit")
    f.seg(0, 0.15, 1.5, end="cap")
    f.spawn(0, 0.5, 1, 0.64)
    f.bad(1, 1.5, 3.9)
    f.seg(1, 0.64, 1.5)
    f.seg(2, 2.5, 3.9, end="arrow")
    return [f]


def child_fix(form):
    f = Fig(form, ["Worker", "Server, own session", "New worker"], [0.5, 1.5, 1.9, 2.9],
            [("Every run", "gets a mark that its children inherit"), ("Time limit", "the system looks for the group and the mark"),
             ("Stopped", "the worker and all children it found"), ("Retry", "starts only after that")])
    f.vline(1.5, 0, 2, "time limit")
    f.seg(0, 0.15, 1.9, end="cap")
    f.spawn(0, 0.5, 1, 0.64)
    f.seg(1, 0.64, 1.9, end="cap")
    for i, t in ((0, 0.32), (1, 0.86)):   # the mark: a small diamond on the line
        x, y = f.X(t), f.Y(i)
        f.add('<path class="file" d="M%g %gl6 -6 6 6 -6 6z"/>' % (x - 6, y))
    f.seg(2, 2.9, 3.9, end="arrow")
    return [f]


def wait_problem(form):
    f = Fig(form, ["Lead agent", "Child agent"], [0.7, 1.15, 1.5, 2.6],
            [("Child agent", "waits for a yes from a person"), ("Lead agent", "asks to wait for the child, up to 20 s"),
             ("Answer at once", "\u201cwaiting\u201d, nothing has changed"), ("Lead asks again", "one more model call, 28 times in my test")], top=22)
    x1, x2, y = f.X(1.15), f.X(3.75), f.Y(0)
    f.add('<path class="ghost" d="M%g %gC%g %g %g %g %g %g"/>' % (x1, y - 7, x1 + (x2 - x1) * .2, y - 40, x2 - (x2 - x1) * .2, y - 40, x2, y - 7))
    f.add('<text x="%g" y="%g" text-anchor="middle">up to 20 s</text>' % ((x1 + x2) / 2 + (x2 - x1) * .2, y - 36 + (0 if f.wide else 0)))
    f.seg(0, 0.15, 3.9, end="arrow")
    n = 10
    w = (f.X(3.7) - f.X(1.2)) / n
    for j in range(n):
        xa = f.X(1.2) + j * w
        f.add('<path class="thin" d="M%g %gq%g 20 %g 0"/>' % (xa, y + 6, w / 2, w))
        f.add('<circle class="fdot" cx="%g" cy="%g" r="3.8"/>' % (xa + w, y))
    f.seg(1, 0.15, 0.6)
    yb = f.Y(1)
    f.add('<path class="cap" d="M%g %gv15M%g %gv15" style="stroke-width:2.2"/>' % (f.X(0.7) - 3.5, yb - 7.5, f.X(0.7) + 3.5, yb - 7.5))
    f.ghost(1, 0.82, 3.9)
    return [f]


def finished_problem(form):
    f = Fig(form, ["Coordinator", "Step A", "Result of A"], E4,
            [("Step A", "is finished, its result is on disk"), ("Coordinator", "is killed before the lead accepts the result"),
             ("Restart", "A was given out and never came back"), ("Step A again", "the same work a second time")])
    f.vline(2.5, 0, 2, "restart")
    f.seg(0, 0.15, 1.4)
    f.cross(0, 1.5)
    f.seg(0, 2.5, 3.9, start=False, end="arrow")
    f.spawn(0, 0.22, 1, 0.3)
    f.seg(1, 0.3, 0.5, end="cap")
    f.dbl(2, 0.5, 3.9)
    f.spawn(0, 2.75, 1, 2.9)
    f.bad(1, 2.9, 3.9, start=True)
    return [f]


def finished_fix(form):
    f = Fig(form, ["Coordinator", "Step A", "Result of A", "Lead agent"], E4,
            [("Step A", "is finished, its result is on disk"), ("Coordinator", "is killed before the lead accepts the result"),
             ("Restart", "looks for the result of A first"), ("Lead agent", "checks the result, A does not run again")])
    f.vline(2.5, 0, 3, "restart")
    f.seg(0, 0.15, 1.4)
    f.cross(0, 1.5)
    f.seg(0, 2.5, 3.9, start=False, end="arrow")
    f.spawn(0, 0.22, 1, 0.3)
    f.seg(1, 0.3, 0.5, end="cap")
    f.dbl(2, 0.5, 3.9)
    f.arrowv(2.75, 0, 2)
    f.seg(3, 0.15, 3.9, end="arrow")
    f.arrowv(3.5, 2, 3)
    f.check(3, 3.5, dy=18)
    return [f]


def second_problem(form):
    f = Fig(form, ["Coordinator", "First agent", "Second agent"], E4,
            [("First agent", "works on the task"), ("Coordinator", "is killed, the first agent works on"),
             ("Restart", "the run counts as failed, the task starts again"), ("Two agents", "on the same task at the same time")])
    top = 20 if f.wide else 30
    f.inband = (1, 2)
    f.add('<rect class="band" x="%g" y="%g" width="%g" height="%g" rx="3"/>' % (f.X(0.22) if f.wide else f.X(0) - 8, f.Y(1) - top, f.X(4.05) - (f.X(0.22) if f.wide else f.X(0) - 8), f.gap + top + 20))
    f.vline(2.5, 0, 2, "restart")
    f.seg(0, 0.15, 1.4)
    f.cross(0, 1.5)
    f.seg(0, 2.5, 3.9, start=False, end="arrow")
    f.spawn(0, 0.3, 1, 0.42)
    f.seg(1, 0.42, 3.9, end="arrow")
    f.spawn(0, 2.62, 2, 2.76)
    f.bad(2, 2.76, 3.9, start=True)
    return [f]


def second_fix(form):
    f = Fig(form, ["Coordinator", "Records on disk", "First agent", "New agent"], E4,
            [("Coordinator", "writes a record of every agent it starts"), ("Coordinator", "is killed, the first agent works on"),
             ("Restart", "reads the records, stops the agents that are left"), ("New agent", "the only one on the task")])
    f.vline(2.5, 0, 3, "restart")
    f.seg(0, 0.15, 1.4)
    f.cross(0, 1.5)
    f.seg(0, 2.5, 3.9, start=False, end="arrow")
    f.dbl(1, 0.5, 3.9)
    f.arrowv(0.5, 0, 1)
    f.spawn(0, 0.3, 2, 0.42)
    f.seg(2, 0.42, 2.8, end="cap")
    f.arrowv(2.65, 1, 0)
    f.arrowv(2.8, 0, 2, dot_at=None)
    f.spawn(0, 3.0, 3, 3.14)
    f.seg(3, 3.14, 3.9, end="arrow")
    return [f]


def retry_problem(form):
    f = Fig(form, ["Job", "Step"], [0.5, 1.5, 2.5, 3.2],
            [("Setting", "try again two times"), ("Step", "fails once"), ("Job", "is closed as failed"), ("Setting", "is never looked at")])
    f.seg(0, 0.15, 2.5, end="cap")
    f.spawn(0, 0.85, 1, 1.0)
    f.seg(1, 1.0, 1.4)
    f.cross(1, 1.5)
    y = f.Y(1)
    for t1, t2 in ((2.72, 3.1), (3.3, 3.68)):
        f.add('<rect class="hole" x="%g" y="%g" width="%g" height="18" rx="9"/>' % (f.X(t1), y - 9, f.X(t2) - f.X(t1)))
    x, y0 = f.X(0.5), f.Y(0)   # the setting: a small tag on the job with two rings, one per promised retry
    f.add('<circle class="file" cx="%g" cy="%g" r="4"/><circle class="file" cx="%g" cy="%g" r="4"/>' % (x - 5, y0 - 12, x + 6, y0 - 12))
    return [f]


def retry_fix(form):
    f = Fig(form, ["Job", "Step"], [0.5, 1.5, 2.0, 3.6],
            [("Setting", "try again two times"), ("Step", "fails"), ("Setting", "is applied: the step starts again"),
             ("Job", "is closed only after all tries")])
    f.seg(0, 0.15, 3.6, end="cap")
    f.spawn(0, 0.85, 1, 1.0)
    f.seg(1, 1.0, 1.4)
    f.cross(1, 1.5)
    for a in (2.0, 2.8):
        f.seg(1, a, a + 0.4)
        f.cross(1, a + 0.5)
    x, y0 = f.X(0.5), f.Y(0)
    f.add('<circle class="file" cx="%g" cy="%g" r="4"/><circle class="file" cx="%g" cy="%g" r="4"/>' % (x - 5, y0 - 12, x + 6, y0 - 12))
    return [f]


DRAWINGS = [
    ("time-limit-dies-with-the-process", time_problem, time_fix),
    ("child-processes-live-on", child_problem, child_fix),
    ("wait-returns-at-once", wait_problem, None),
    ("finished-work-runs-again", finished_problem, finished_fix),
    ("second-agent-on-the-same-task", second_problem, second_fix),
    ("retry-never-happens", retry_problem, retry_fix),
]


def inline(slug, kind):
    """Both forms of one drawing for a page: the wide one and the phone one, switched by CSS."""
    fn = [d for d in DRAWINGS if d[0] == slug][0][1 if kind == "problem" else 2]
    out = ""
    for form in ("wide", "phone"):
        svg, W, H, alt = compose(fn(form), standalone=False, ident="%s-%s" % (kind, form))
        out += svg
    return out
