# SDK image for the worker and the bank; the code is copied into each container by run.py. Python 3.12 from the local faultlab-base.
# conductor-python 2.1.0 pinned by hash; its dependencies as pip resolves them, listed in /app/freeze.txt (copied into every run's folder).
FROM faultlab-base:latest
RUN python3 -m venv /app/venv && printf 'conductor-python==2.1.0 --hash=sha256:668605b34af755390c3f17e4ab7e5117ea9d3f891ef2ab2139ec145d8c44c160\n' > /tmp/pin.txt \
 && mkdir /tmp/wh && /app/venv/bin/pip download --no-deps --only-binary=:all: -d /tmp/wh --require-hashes -r /tmp/pin.txt \
 && /app/venv/bin/pip install --no-cache-dir /tmp/wh/*.whl && /app/venv/bin/pip freeze > /app/freeze.txt && rm -rf /tmp/wh /tmp/pin.txt
