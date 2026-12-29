set -u
P="$1"
OUT="$2"
V="$3"
export PATH="$4:$PATH" PYTHONPATH=apps/api:apps/api/tests:scripts
for i in $(seq 1 50); do
  if test -s "$OUT/build.json" && curl --noproxy '*' -fsS http://127.0.0.1:5173/api/health >/dev/null 2>&1; then break; fi
  sleep 2
done
test -s "$OUT/build.json" || exit 1
run() {
  name="$1"
  shift
  nice -n 8 "$V" "$@" > "$OUT/$name.log" 2>&1
  printf '%s %s\n' "$name" "$?" >> "$OUT/extra-status.txt"
}
extra() {
  run navigation scripts/smoke_navigation_contrast.py --chrome /usr/bin/google-chrome --report "$OUT/navigation-contrast.json"
  run drawer docs/acceptance/design-next/e47ca8b/navigation_geometry.py --chrome /usr/bin/google-chrome --output "$OUT/drawer"
  run evaluation-drafts scripts/smoke_evaluation_drafts.py --chrome /usr/bin/google-chrome
  run home-assistant docs/acceptance/design-next/8f757af/fixtures/home_assistant.py "$OUT"
  run foundations docs/acceptance/design-next/8f757af/fixtures/visual_foundations.py "$OUT"
  run zoom docs/acceptance/assets/p07-local-ab7220d/fixtures/actual_zoom.py "$OUT"
}
visual() {
  run matrix docs/acceptance/design-next/8f757af/fixtures/screen_matrix.py "$OUT"
  run advanced-screens docs/acceptance/assets/p07-local-ab7220d/fixtures/advanced_screens.py "$OUT"
  run secured-entry docs/acceptance/design-next/8f757af/fixtures/secured_entry.py "$OUT"
}
case "$5" in
core|advanced) nice -n 8 "$V" "$OUT/run_suites.py" "$OUT" "$5" > "$OUT/$5.jsonl";;
extra) extra;;
visual) visual;;
esac
