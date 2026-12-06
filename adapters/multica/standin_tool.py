#!/usr/bin/env python3
"""The tool the real `claude` binary runs (through its Bash tool) when Multica's daemon is pointed at the real binary
instead of the stand-in (amendment A3, c). Usage: standin_tool.py PROMPT_FILE

It does what the stand-in does after it has read the prompt (`standin.run_task`): the scripted lead for an issue with
`ROLE: lead`, the fake worker `fw` with the cell's fault for an issue with `NODE: X`. The long-holding worker of F7b is
therefore a child of the real binary's Bash tool, and the question the cell asks becomes: does the real binary, and its
tool process, survive the daemon's death? Environment as for the stand-in (FW_RUN_DIR, FW_WORKSPACE, FW_MULTICA_CLI,
and the daemon's MULTICA_* variables, which reach the tool through the binary).
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import standin  # noqa: E402


def main():
    with open(sys.argv[1]) as f:
        text = f.read()
    kind, code = standin.run_task(text)
    return 0 if kind == 'lead' else code


if __name__ == '__main__':
    sys.exit(main())
