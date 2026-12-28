"""Recounts the table in README.md from the files here."""
import pathlib, re, sys
H = pathlib.Path(__file__).parent
want = {'tmux-33': ('tmux 3.3a', 37, [], 36, 0), 'tmux-38': ('tmux 3.8a', 17, [331, 330], 0, 17)}


def main():
    bad = 0
    for d, w in want.items():
        s = [int(x) for x in (H / d / 'starts').read_text().split()]
        log = (H / d / 'supervisor.excerpt.log').read_text()
        got = (re.search(r'tmux 3\.\w+', (H / d / 'versions.txt').read_text())[0], len(s), [b - a for a, b in zip(s, s[1:]) if b - a > 200],
               log.count('cleaned dead runtime session'), log.count('unexpected pane process state'))
        print('ok  ' if got == w else 'FAIL', d, got, '' if got == w else f'README says {w}')
        bad += got != w
    return int(bad > 0)


if __name__ == '__main__':
    sys.exit(main())
