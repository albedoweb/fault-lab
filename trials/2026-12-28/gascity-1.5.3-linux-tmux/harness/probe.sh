# What a tmux prints for a dead pane, in the format gc reads. Usage: sh probe.sh
for T in /usr/bin/tmux /opt/tmux38/bin/tmux; do
  d=$(mktemp -d /tmp/p.XXXXXX)
  $T -S $d/s -f /dev/null new-session -d -s p 'sleep 2; kill -9 $$' \; set-option -t p remain-on-exit on
  echo "$($T -V) alive: $($T -S $d/s display-message -t p -p 'pane_pid=[#{pane_pid}] pane_dead=#{pane_dead}')"
  sleep 3
  echo "$($T -V) dead:  $($T -S $d/s display-message -t p -p 'pane_pid=[#{pane_pid}] pane_dead=#{pane_dead} signal=#{pane_dead_signal}')"
  $T -S $d/s kill-server; rm -rf $d
done
