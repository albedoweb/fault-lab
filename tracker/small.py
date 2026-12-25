"""The small drawings of the home page, one per type of failure, and the marks of the key.

The look is not here: the classes of the paths get their colours in look/base.css and look/site.css.
"""


class D:
    """The marks that every small drawing is made of. Colours and widths are in look/*.css."""
    dot, al, ah, xs, cap = 3.4, 10, 4.8, 5.2, 7.5

    def dotm(self, x, y, cls="fi"):
        return '<circle class="%s" cx="%g" cy="%g" r="%g"/>' % (cls, x, y, self.dot)

    def arrow(self, x, y, cls="fi"):
        return '<path class="%s" d="M%g %g %g %g %g %gz"/>' % (cls, x, y - self.ah, x + self.al, y, x, y + self.ah)

    def cross(self, x, y):
        s = self.xs
        return '<path class="x" d="M%g %gl%g %gM%g %gl%g %g"/>' % (x - s, y - s, 2 * s, 2 * s, x + s, y - s, -2 * s, 2 * s)

    def capm(self, x, y):
        return '<path class="cap" d="M%g %gV%g"/>' % (x, y - self.cap, y + self.cap)

    def line(self, x1, x2, y, start=True, end=None):
        o = '<path class="ln" d="M%g %gH%g"/>' % (x1, y, x2)
        if start:
            o += self.dotm(x1, y)
        if end == "arrow":
            o += self.arrow(x2, y)
        return o

    def bad(self, x1, x2, y, arrow=True, start=False):
        # the tape: a thin black-and-yellow striped band with a hairline edge
        o = '<path class="badedge" d="M%g %gH%g"/><path class="bad" d="M%g %gH%g"/>' % (x1, y, x2, x1 + .8, y, x2 - .8)
        if start:
            o += self.dotm(x1, y, "fbad")
        if arrow:
            o += self.arrow(x2 + 1.5, y, "fbad")
        return o

    def spawn(self, x, y1, x2, y2, cls="thin"):
        return '<path class="%s" d="M%g %gC%g %g %g %g %g %g"/>' % (cls, x, y1, x, y1 + (y2 - y1) * .7, x + (x2 - x) * .2, y2, x2, y2)

    def text(self, x, y, s, cls=""):
        return '<text%s x="%g" y="%g">%s</text>' % (' class="%s"' % cls if cls else "", x, y, s)

    def vline(self, x, y1, y2, cls="lim"):
        return '<path class="%s" d="M%g %gV%g"/>' % (cls, x, y1, y2)

    def clock(self, x, y, ghost=False):
        if ghost:
            return '<circle class="paper" cx="%g" cy="%g" r="7"/><circle class="ghost" cx="%g" cy="%g" r="7"/>' % (x, y, x, y)
        return ('<circle class="paper" cx="%g" cy="%g" r="7"/><circle class="thin" cx="%g" cy="%g" r="7"/>'
                '<path class="thin" d="M%g %gV%gl3 2"/>') % (x, y, x, y, x, y - 4, y)

    def past(self, x, y1, y2):
        return '<path class="past" d="M%g %gH340V%gH%gz"/>' % (x, y1, y2, x)

    def axis(self, y):
        o = '<path class="axis" d="M14 %gH318"/><path class="fs" d="M318 %g 326 %g 318 %gz"/>' % (y, y - 3, y, y + 3)
        o += "".join('<path class="axis" d="M%g %gv%g"/>' % (x, y, -6 if (x - 14) % 76 == 0 else -3) for x in range(14, 310, 19))
        o += '<text class="ax" x="14" y="%g">TIME</text>' % (y + 13)
        return o

    def svg(self, h, title, tid, body):
        return ('<svg class="d" viewBox="0 0 340 %d" role="img" aria-labelledby="%s"><title id="%s">%s</title>%s</svg>'
                % (h, tid, tid, title, body))


def tile(d, h, title, tid, body):
    """A small drawing for a tile of the home page: viewBox 340 wide, labels 15 units (never under 11 px on screen), a bare ruler."""
    y = h - 8
    ruler = '<path class="axis" d="M14 %gH318"/><path class="fs" d="M318 %g 326 %g 318 %gz"/>' % (y, y - 3, y, y + 3)
    ruler += "".join('<path class="axis" d="M%g %gv%g"/>' % (x, y, -6 if (x - 14) % 76 == 0 else -3) for x in range(14, 310, 19))
    return ('<svg class="d tl" viewBox="0 0 340 %d" role="img" aria-labelledby="%s"><title id="%s">%s</title>%s%s</svg>'
            % (h, tid, tid, title, body, ruler))


def t1(d):
    o = d.past(214, 46, 92)
    o += d.text(14, 17, "parent")
    o += d.line(18, 96, 30) + d.cross(110, 30)
    o += '<path class="ghost" d="M124 30H204"/>' + d.vline(214, 38, 92, "ghost") + d.clock(214, 30, True)
    o += d.text(228, 35, "limit")
    o += d.spawn(40, 32, 58, 72) + d.text(72, 63, "command")
    o += d.bad(214, 296, 72) + d.line(58, 214, 72)
    return tile(d, 112, "A parent process holds the time limit and starts a command. The parent is killed, the limit is gone with it, "
                "and the command runs on past the point where it should have been stopped.", "t1", o)


def t2(d):
    o = d.past(186, 46, 92)
    o += d.text(14, 17, "worker")
    o += d.line(18, 186, 30) + d.vline(186, 12, 92) + d.capm(186, 30)
    o += d.text(196, 22, "limit")
    o += d.spawn(44, 32, 62, 72) + d.text(76, 63, "child")
    o += d.bad(186, 296, 72) + d.line(62, 186, 72)
    return tile(d, 112, "A worker reaches its time limit and is stopped. A child process it had started is not stopped and keeps running.", "t2", o)


def t3(d):
    o = d.text(14, 24, "lead")
    o += d.line(18, 300, 38, end="arrow")
    o += "".join('<path class="thinbad" d="M%g 44q10 18 20 0"/>' % x for x in range(100, 280, 20))
    o += "".join('<circle class="fdot" cx="%g" cy="38" r="3.6"/>' % x for x in range(120, 300, 20))
    o += d.text(14, 72, "child")
    o += d.line(18, 52, 84) + '<path class="cap" d="M62 77v14M69 77v14" style="stroke-width:2"/>'
    o += '<path class="ghost" d="M82 84H300"/>' + d.text(150, 76, "waits for a person")
    return tile(d, 112, "A child pauses and waits for a person. The lead's wait returns at once, again and again, "
                "and every return costs a model call.", "t3", o)


def t4(d):
    o = d.past(178, 34, 92)
    o += d.line(18, 62, 56) + d.capm(62, 56) + '<path class="thin" d="M34 42l4 4 7-8" style="stroke-width:1.6"/>'
    o += d.line(84, 128, 56) + d.capm(128, 56) + '<path class="thin" d="M100 42l4 4 7-8" style="stroke-width:1.6"/>'
    o += d.text(36, 80, "1") + d.text(102, 80, "2")
    o += d.cross(152, 56)
    o += d.vline(178, 12, 92) + d.text(187, 24, "restart")
    o += d.bad(200, 296, 56, start=True) + d.text(200, 80, "2 again", "n")
    return tile(d, 112, "Step one and step two are finished. The gateway crashes and restarts, and step two, already finished, runs a second time.", "t4", o)


def t5(d):
    o = '<rect class="band" x="44" y="48" width="290" height="46" rx="3"/>'
    o += d.text(14, 16, "daemon")
    o += d.line(18, 96, 28) + d.cross(110, 28)
    o += d.vline(170, 10, 94) + d.text(179, 19, "restart")
    o += d.line(170, 300, 28, start=False, end="arrow")
    o += d.spawn(38, 30, 58, 62) + d.line(58, 300, 62, end="arrow")
    o += d.spawn(184, 30, 206, 82) + d.bad(206, 296, 82, start=True)
    return tile(d, 112, "A daemon crashes and restarts while its first agent still works on a task. After the restart it starts a second agent "
                "on the same task, and both run side by side.", "t5", o)


def t6(d):
    o = d.text(14, 36, "step")
    o += d.line(18, 84, 50) + d.cross(98, 50) + d.text(82, 78, "fails")
    o += '<rect class="hole" x="140" y="41" width="60" height="18" rx="9"/><rect class="hole" x="222" y="41" width="60" height="18" rx="9"/>'
    o += d.text(211, 26, "retry: set, never run", "m n")
    return tile(d, 112, "A step is set to be retried after a failure. It fails once, and no retry ever runs.", "t6", o)


def mini(d, kind):
    """Small pictures for the key and the counts, viewBox 60 x 20."""
    y = 10
    if kind == "run":
        b = d.dotm(6, y) + '<path class="ln" d="M6 %gH54"/>' % y
    elif kind == "kill":
        b = '<path class="ln" d="M4 %gH34"/>' % y + d.cross(46, y)
    elif kind == "stop":
        b = '<path class="ln" d="M4 %gH40"/>' % y + d.capm(48, y)
    elif kind == "bad":
        b = d.bad(6, 42, y)
    elif kind == "found":
        b = '<path class="ln" d="M4 %gH24"/>' % y + d.bad(24, 54, y, arrow=False)
    elif kind == "fixed":
        b = '<path class="ln" d="M4 %gH40"/>' % y + d.capm(48, y)
    return '<svg class="d" viewBox="0 0 60 20" aria-hidden="true">%s</svg>' % b


D1 = D()
SMALL = {
    'time-limit-dies-with-the-process': t1,
    'child-processes-live-on': t2,
    'wait-returns-at-once': t3,
    'finished-work-runs-again': t4,
    'second-agent-on-the-same-task': t5,
    'retry-never-happens': t6,
}


def small(slug):
    return SMALL[slug](D1)


def mark(kind):
    return mini(D1, kind)
