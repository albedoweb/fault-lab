#!/usr/bin/env python3
"""make_previews.py: preview.png of every problem page, for links in chats and on X. Run it by hand after a change of a name or figure.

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
import catalog  # noqa: E402


def main(chrome):
    for p in build.problems():
        svg, _, height = catalog.svg(p['figures']['problem'], True)
        body = ('<!DOCTYPE html><meta charset="utf-8"><body style="margin:0;width:1200px;height:630px;background:#fff;display:flex;flex-direction:column;'
                'justify-content:center;font-family:-apple-system,Helvetica,Arial,sans-serif;color:#1f2328">'
                '<div style="padding:0 30px 18px"><div style="font-size:24px;color:#59636e">Faults in multi-agent systems</div>'
                '<div style="font-size:%dpx;font-weight:650;line-height:1.15;margin-top:8px">%s</div></div><div style="padding:0 30px">%s</div></body>' % (
                    46 if height > 300 else 58, html.escape(p['name']), svg.replace('<svg ', '<svg style="width:100%;height:auto" ', 1)))
        with tempfile.TemporaryDirectory() as tmp:
            source = os.path.join(tmp, 'p.html')
            with open(source, 'w', encoding='utf-8') as f:
                f.write(body)
            out = os.path.join(build.SITE, 'problems', p['slug'], 'preview.png')
            subprocess.run([chrome, '--headless', '--hide-scrollbars', '--user-data-dir=' + os.path.join(tmp, 'profile'), '--window-size=1200,630',
                            '--screenshot=' + out, 'file://' + source], check=True, stderr=subprocess.DEVNULL, stdout=subprocess.DEVNULL, timeout=60)
        print(os.path.relpath(out, HERE))


if __name__ == '__main__':
    main(sys.argv[1])
