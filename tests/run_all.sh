#!/usr/bin/env bash
# Runs every test suite of the repository and prints a summary.
#
#   tests/run_all.sh            all suites (about 30 s)
#   tests/run_all.sh --quick    without the real-time GPIO threads and the browser test (about 5 s)
#
# Needs: Python 3.11+, Flask, Ruff (optional: linting is skipped without it); the browser test also needs the
# Python module `playwright` with Chromium (it is skipped, not failed, when they are missing).
set -u
cd "$(dirname "$0")/.." || exit 2
quick=0
[ "${1:-}" = "--quick" ] && quick=1

total_ok=0
total_fail=0
failed_suites=()
skipped=()

run_suite() {                                   # run_suite <name> <command...>
    local name="$1"
    shift
    printf '\n=== %s ===\n' "$name"
    local out
    out="$("$@" 2>&1)"
    local rc=$?
    printf '%s\n' "$out" | grep -v '^- t_' | tail -n 25
    local line
    line="$(printf '%s\n' "$out" | grep -E '^CHECKS [0-9]+ [0-9]+$' | tail -n 1)"
    if [ -z "$line" ]; then
        failed_suites+=("$name (pas de résultat, code $rc)")
        return
    fi
    set -- $line
    total_ok=$((total_ok + $2))
    total_fail=$((total_fail + $3))
    if [ "$rc" -ne 0 ] || [ "$3" -ne 0 ]; then
        failed_suites+=("$name")
    fi
    if printf '%s\n' "$out" | grep -q '^IGNORÉ'; then
        skipped+=("$name")
    fi
}

if command -v ruff >/dev/null 2>&1; then
    printf '=== ruff ===\n'
    if ruff check --no-cache .; then :; else failed_suites+=("ruff"); fi
else
    printf '=== ruff : non installé, vérification de style ignorée ===\n'
    skipped+=("ruff")
fi

run_suite "contenu, données, traductions"    python3 -I tests/test_content.py
run_suite "déploiement"           python3 -I tests/test_deploy.py
run_suite "serveur web"           python3 -I tests/test_web.py
run_suite "WiFi"                  python3 -I tests/test_wifi.py
if [ "$quick" -eq 0 ]; then
    run_suite "GPIO (bouton, encodeur, potard)"  python3 -I tests/test_gpio.py
    run_suite "page dans un navigateur"          python3 -I tests/test_ui.py
else
    skipped+=("GPIO" "navigateur")
fi

printf '\n==================== RÉSUMÉ ====================\n'
printf 'vérifications réussies : %d\nvérifications en échec  : %d\n' "$total_ok" "$total_fail"
[ "${#skipped[@]}" -gt 0 ] && printf 'ignoré                  : %s\n' "${skipped[*]}"
if [ "${#failed_suites[@]}" -gt 0 ]; then
    printf 'SUITES EN ÉCHEC         : %s\n' "${failed_suites[*]}"
    exit 1
fi
printf 'TOUT EST VERT\n'
