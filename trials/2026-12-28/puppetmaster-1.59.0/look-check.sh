# Can the look of limit.sh (`ps -o stat= -p PID`) see a `sleep` child in this container? Without Puppetmaster.
echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) | Debian $(cat /etc/debian_version) | $(ps -V) | puppetmaster $(/opt/puppetmaster/bin/python3 -c 'import importlib.metadata as m;print(m.version("puppetmaster-ai"))') (installed, not started)"
for kind in own same; do for n in 1 2 3; do
 if [ $kind = own ]; then setsid /bin/sleep 60 & else /bin/sleep 60 & fi; p=$!; sleep 1
 st=$(ps -o stat= -p $p); echo "look check $kind sleep $n | running | child ${st:-gone} |"
 kill -9 $p; wait $p 2>/dev/null
 st=$(ps -o stat= -p $p); echo "look check $kind sleep $n | after kill -9 by this script | child ${st:-gone} |"
done; done
