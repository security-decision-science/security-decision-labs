#!/usr/bin/env bash
# Fails if the frontend computes risk numbers itself.
#
# Rule: every risk figure the app shows comes from the simulation engine
# (risk_service). The browser may display, format and compare engine output,
# but it must not compute LEF, loss magnitude or annual loss, and it must not
# use random numbers to make "simulations".
#
# Allowed exceptions (each is labelled in the UI):
#   src/hooks/useFairCalculation.ts  offline fallback, shown with an "engine unavailable" notice
#   src/components/SanityChecks.tsx  input warning threshold, not a displayed result
set -euo pipefail
cd "$(dirname "$0")/.."

ALLOW='^src/(hooks/useFairCalculation\.ts|components/SanityChecks\.tsx):'
PATTERNS=(
  'Math\.random'
  'threatEventFrequency \*'
  'tefP50 \*'
  'susceptibility(P50)? / 100'
  'susc / 100'
  'slef / 100'
  'secondary \* slef'
  'calculate(LEF|LossMagnitude|PrimaryLoss|SecondaryLoss)'
)

found=0
for pattern in "${PATTERNS[@]}"; do
  hits=$(grep -rnE "$pattern" src --include='*.ts' --include='*.tsx' \
         | grep -vE "$ALLOW" || true)
  if [[ -n "$hits" ]]; then
    echo "Client-side risk arithmetic ($pattern):"
    echo "$hits"
    found=1
  fi
done

if [[ $found -ne 0 ]]; then
  echo
  echo "The frontend must show engine results, not compute them. See scripts/check_engine_only.sh."
  exit 1
fi
echo "OK: no client-side risk arithmetic outside the allow-list."
