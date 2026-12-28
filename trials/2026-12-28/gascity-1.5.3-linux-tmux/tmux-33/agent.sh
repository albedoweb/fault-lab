date +%s >> "$GC_CITY/starts"; cd "$GC_CITY"; gc hook --claim --json; sleep 25; kill -KILL $$
