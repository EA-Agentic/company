# Reproduction commands

Run the following from the root of the frozen source checkout. The fixture files come from this evidence branch and can sit outside that checkout. Runtime versions were Node 24.21.0, Python 3.12.14, Google Chrome 158.0.8127.88, Orca 42.0 and native PostgreSQL 17.12. The Local and secured APIs use private fixture directories and reject test-page mutations. Browser launches request the Chromium sandbox. The supported loopback ports are 5200 and 5201.

```sh
export PYTHONPATH=apps/api:apps/api/tests:scripts
export CANDIDATE=a4ab417242b499eabc389e2257cefcdacad7601e
npm --prefix apps/web ci
VITE_AGENTIC_COMPANY_REVISION="$CANDIDATE" npm --prefix apps/web run build
npm --prefix apps/web test

OUT="$(mktemp -d /dev/shm/ac-a4ab417.XXXXXX)"
mkdir "$OUT/oidc"
python "$FIXTURES/preview.py" local "$OUT/local" seed
DATABASE_URL="sqlite:///$OUT/oidc/preview.sqlite3" \
  python -m alembic -c apps/api/alembic.ini upgrade head
openssl req -x509 -newkey rsa:2048 -nodes -days 1 -subj /CN=127.0.0.1 \
  -addext subjectAltName=IP:127.0.0.1 -keyout "$OUT/oidc/tls.key" -out "$OUT/oidc/tls.crt"
chmod 600 "$OUT/oidc/tls.key"
python "$FIXTURES/preview.py" oidc "$OUT/oidc" seed
python "$FIXTURES/preview.py" local "$OUT/local" serve &
python "$FIXTURES/preview.py" oidc "$OUT/oidc" serve &

for theme in light dark; do
  for repeat in 1 2; do
    python "$FIXTURES/real_matrix.py" --fixture "$OUT/local/fixture-private.json" \
      --theme "$theme" --repeat "$repeat" --output "$OUT/local-$theme-$repeat"
  done
  python "$FIXTURES/real_matrix.py" --fixture "$OUT/local/fixture-private.json" \
    --theme "$theme" --native-zoom --output "$OUT/zoom-$theme"
  python "$FIXTURES/authority.py" --scratch "$OUT/oidc" \
    --theme "$theme" --output "$OUT/authority-clean-$theme.json"
done
```

The preview seeding commands are run with isolated environment variables, no inherited provider settings and no scheduler. The private fixture JSON contains transient browser sessions. Keep that file and the two databases outside Git. Only sanitized reports and synthetic screenshots are committed. The repeated legacy probes use the unchanged [focused observer](../cfffa4c/fixtures/assistant_observer.py) and [matrix driver](../cfffa4c/fixtures/assistant_matrix.py) and their original 390-by-440 and native zoom selectors. The larger matrix verifies exact recorded draft and image bytes and retains separate geometry before keyboard recovery.

- `python scripts/smoke_workspace_assistant_browser.py --base-url http://127.0.0.1:5200 --chrome /usr/bin/google-chrome --evidence-dir "$OUT/assistant"`
- `python scripts/smoke_workspace_recovery_browser.py --base-url http://127.0.0.1:5200 --chrome /usr/bin/google-chrome --output "$OUT/recovery"`
- `python scripts/smoke_navigation_contrast.py --base-url http://127.0.0.1:5200 --report "$OUT/contrast.json"`
- `python scripts/smoke_workspace_journeys_browser.py --port 5570 --output "$OUT/service-repeat"`
- `python scripts/smoke_ux1_accessibility_browser.py --base-url http://127.0.0.1:5200 --workspace-id 12345678-1234-4123-8123-123456789abc --chrome /usr/bin/google-chrome --width 390 --report "$OUT/axe-390.json"`. Repeat at width 1440.
- Real Orca uses the retained [native launcher](../66c1b53/followup-20261229/fixtures/run_orca_probe.sh) and [command probe](../8244a4b/fixtures/command_orca.py), with `P07_BASE_URL=http://127.0.0.1:5200` and both values of `P07_THEME`.
- `python -m pytest -n 2 -q apps/api/tests/test_{config_publications,acp_delivery,ag_ui_network,conversation_compaction,skill_improvements,operational_reservations,run_history,retention_policy,database_process_role,native_recovery_faults}.py`
- `python -m pytest -q scripts/tests/test_{agentic_acp,smoke_private_server}.py`
- `python docs/acceptance/design-next/cfffa4c/fixtures/local_pg.py roles "$OUT/postgres-roles.json"` with `P07_TEST_PG_BIN` set to the extracted PostgreSQL 17 binaries and the repository role harness. The [capacity driver](../cfffa4c/fixtures/capacity_pg.py) uses the [restricted preview](../cfffa4c/fixtures/restricted_preview.py) and a fresh cluster. The Team and configuration paging checks use the retained fixtures in the same directory.
- `python scripts/implementation_plan.py validate`, `python scripts/program_plan.py validate`, `python scripts/program_plan.py status`, `python scripts/check_public_language.py`, `git diff --cached --check` and `python -m mkdocs build --strict`.
