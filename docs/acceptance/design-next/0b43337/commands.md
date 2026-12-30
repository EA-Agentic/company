# Local replay

Run from the root of the recorded source. Set `FIXTURES` to this packet's fixture directory in the evidence branch. The system Chrome was 158.0.8127.88, Orca 42.0 and native PostgreSQL 17.12. Node was 24.21.0 and Python was 3.12.14. Preview servers bind loopback. Use a disposable environment without inherited provider or production settings.

```sh
export PYTHONPATH="$FIXTURES:apps/api:apps/api/tests:scripts"
OUT="$(mktemp -d /dev/shm/ac-0b43337.XXXXXX)"
mkdir "$OUT/oidc"
npm --prefix apps/web ci
VITE_AGENTIC_COMPANY_REVISION="$(git rev-parse HEAD)" npm --prefix apps/web run build
npm --prefix apps/web test

DATABASE_URL="sqlite:///$OUT/oidc/preview.sqlite3" \
  python -m alembic -c apps/api/alembic.ini upgrade head
openssl req -x509 -newkey rsa:2048 -nodes -days 2 -subj /CN=127.0.0.1 \
  -addext subjectAltName=IP:127.0.0.1 -keyout "$OUT/oidc/tls.key" -out "$OUT/oidc/tls.crt"
chmod 600 "$OUT/oidc/tls.key"
for mode in local oidc; do
  python "$FIXTURES/preview.py" "$mode" "$OUT/$mode" seed
  python "$FIXTURES/preview.py" "$mode" "$OUT/$mode" serve &
done

for theme in light dark; do
  for repeat in 1 2; do
    python "$FIXTURES/real_matrix.py" --fixture "$OUT/local/fixture-private.json" \
      --theme "$theme" --repeat "$repeat" --output "$OUT/local-$theme-$repeat"
  done
  xvfb-run -a -s '-screen 0 1400x950x24' python "$FIXTURES/real_matrix.py" \
    --fixture "$OUT/local/fixture-private.json" --theme "$theme" --native-zoom --output "$OUT/zoom-$theme"
  python "$FIXTURES/authority.py" --scratch "$OUT/oidc" --theme "$theme" \
    --extended --output "$OUT/auth-$theme.json"
done
python "$FIXTURES/pointer.py" "$OUT"
python "$FIXTURES/shell_scope.py" "$OUT"

export PLAYWRIGHT_BROWSERS_PATH="$OUT/chromium"
export CHROME_EXECUTABLE=/usr/bin/google-chrome
python -m playwright install chromium
python -m pytest -p sandbox_for_tests -n 2 -q \
  docs/acceptance/assets/manual-task-recovery/test_browser.py --junitxml="$OUT/manual.xml"
```

The synthetic secured fixture's session file stays in its private directory. The old thread and the second account's thread carry distinct markers. `shell_scope.py` deliberately withholds the second workspace from the second account, and restores the disposable fixture membership after the case.

- The repository Assistant, recovery and contrast smokes run through `run_browser.py` with `--base-url http://127.0.0.1:5204 --chrome /usr/bin/google-chrome`. Axe uses the repository fixture Workspace ID `12345678-1234-4123-8123-123456789abc` at widths 390 and 1440.
- Real Orca uses the [isolated launcher](../66c1b53/followup-20261229/fixtures/run_orca_probe.sh) and the existing [command fixture](../8244a4b/fixtures/command_orca.py), or `assistant_orca.py` from this packet. Run one Orca session at a time. Set `P07_BASE_URL=http://127.0.0.1:5204` and `P07_THEME`. The Assistant launcher's private output marker supplies the seed Workspace and thread IDs from the Local fixture.
- Run `pytest -n 2 -q apps/api/tests/test_{config_publications,acp_delivery,ag_ui_network,conversation_compaction,skill_improvements,operational_reservations,run_history,retention_policy,database_process_role,native_recovery_faults}.py scripts/tests/test_{agentic_acp,smoke_private_server,p07_status}.py`.
- Use the retained [native PostgreSQL role harness](../cfffa4c/fixtures/local_pg.py) with `roles "$OUT/postgres-roles.json"`. Run `acceptance "$OUT/postgres-recovery.xml" apps/api/tests/test_native_recovery_faults.py` on a separate fresh test cluster with the same harness.
- Native 400% capture repeats used the same matrix assertion followed by system Python `PIL.ImageGrab.grab()` under Xvfb. The browser geometry is the clickability assertion. The screen capture shows the actual high-zoom window.
