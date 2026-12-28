"""What the person's surfaces read: OMH's Desktop listing (`desktop_runs.list_runs`, `run_detail`) of one store.
    t6_list.py <plugin-src> <omh-store> <hermes-home>"""
import json
import sys
from pathlib import Path

sys.path.insert(0, sys.argv[1])
from omh import desktop_runs  # noqa: E402

store, home = Path(sys.argv[2]), Path(sys.argv[3])
folders = [p for p in (store / 'runtime' / 'dag').iterdir() if p.is_dir()]
print(json.dumps({'list': desktop_runs.list_runs(store, home),
                  'detail': [desktop_runs.run_detail(store, home, f.name, 'toy') for f in folders]}, default=str))
