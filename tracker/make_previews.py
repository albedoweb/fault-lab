#!/usr/bin/env python3
"""make_previews.py: preview.png of every problem page, for links in chats and on X. Run it by hand after a change of a name or drawing.

    python3 tracker/make_previews.py /path/to/chrome

Needs Chrome or Chromium. The images are not part of `build.py --check`, because another browser version gives other bytes.
"""
import html
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build  # noqa: E402
import drawings  # noqa: E402
import look  # noqa: E402

PAGE = """<!DOCTYPE html><meta charset="utf-8"><style>%s
body{margin:0;width:1200px;height:630px;box-sizing:border-box;padding:0 40px;background:#fff;color:#14181a;display:flex;flex-direction:column;justify-content:center;font-family:Barlow}
p{margin:0;font-size:24px;color:#5b6569}h1{margin:6px 0 22px;font-size:54px;font-weight:300;line-height:1.12}
svg{display:block;width:auto;max-width:100%%;height:auto;max-height:%dpx;margin:0 auto 0 0}</style>
<p>Faults in multi-agent systems</p><h1>%s</h1>%s"""


def main(chrome):
    draw = {slug: problem for slug, problem, _ in drawings.DRAWINGS}
    for p in build.problems():
        svg = drawings.compose(draw[p['slug']]('wide'), mark=look.MARK)[0]
        with tempfile.TemporaryDirectory() as tmp:
            source = os.path.join(tmp, 'p.html')
            with open(source, 'w', encoding='utf-8') as f:
                f.write(PAGE % (drawings.font_css(), 440, html.escape(p['name']), svg))
            out = os.path.join(build.SITE, 'problems', p['slug'], 'preview.png')
            subprocess.run([chrome, '--headless', '--hide-scrollbars', '--user-data-dir=' + os.path.join(tmp, 'profile'), '--window-size=1200,630',
                            '--screenshot=' + out, 'file://' + source], check=True, stderr=subprocess.DEVNULL, stdout=subprocess.DEVNULL, timeout=60)
        print(os.path.relpath(out, HERE))


if __name__ == '__main__':
    main(sys.argv[1])
