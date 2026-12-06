#!/bin/zsh
# usage: overpass.sh <query-file> <out.json>
q=$(cat "$1"); out="$2"
mirrors=(https://overpass-api.de/api/interpreter https://overpass.private.coffee/api/interpreter https://overpass.osm.jp/api/interpreter)
for attempt in 1 2 3 4 5 6; do
  for u in $mirrors; do
    code=$(curl -s -m 120 -A 'osm-roblox-map/0.1' -w '%{http_code}' "$u" --data-urlencode "data=$q" -o "$out.tmp")
    if [[ $code == 200 ]] && python3 -I -c 'import json,sys;json.load(open(sys.argv[1]))' "$out.tmp" 2>/dev/null; then
      mv "$out.tmp" "$out"; echo "OK via $u (attempt $attempt)"; exit 0
    fi
    echo "fail $code $u"
  done
  sleep $((attempt*10))
done
exit 1
