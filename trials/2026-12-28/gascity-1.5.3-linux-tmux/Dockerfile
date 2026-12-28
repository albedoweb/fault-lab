FROM faultlab-base:latest AS build
USER root
RUN apt-get update && apt-get install -y --no-install-recommends build-essential bison pkg-config libevent-dev libncurses-dev
COPY dl/tmux38/tmux-3.8a.tar.gz /src/
RUN mkdir /src/t && tar -xzf /src/tmux-3.8a.tar.gz -C /src/t --strip-components=1 && cd /src/t && ./configure --prefix=/opt/tmux38 && make -j2 && make install

FROM faultlab-base:latest
USER root
RUN apt-get update && apt-get install -y --no-install-recommends tmux jq lsof procps git util-linux libevent-core-2.1-7 libtinfo6 && rm -rf /var/lib/apt/lists/*
COPY --from=build /opt/tmux38 /opt/tmux38
COPY dl /tmp/dl
COPY downloads.sha256 /tmp/dl/
RUN cd /tmp/dl && sha256sum -c downloads.sha256 && mkdir gcx bdx doltx && tar -xzf gc/*.tar.gz -C gcx && tar -xzf bd/*.tar.gz -C bdx && tar -xzf dolt/*.tar.gz -C doltx \
 && install -m 755 gcx/gc bdx/bd doltx/dolt-linux-arm64/bin/dolt /usr/local/bin/ && cd / && rm -rf /tmp/dl
RUN printf '#!/bin/sh\nexit 0\n' > /usr/local/bin/claude && chmod 755 /usr/local/bin/claude
ENTRYPOINT []
