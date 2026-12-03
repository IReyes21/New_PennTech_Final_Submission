#!/usr/bin/env bash
# Runs every prototype and its tests. Needs Python 3 and a Java JDK (javac, java).
set -e
cd "$(dirname "$0")"
for d in 1_imperative 3_functional 4_declarative; do
  echo "=== $d ==="
  (cd $d && python3 -m unittest -v 2>&1 | tail -n +1)
done
echo "=== 2_object_oriented ==="
(cd 2_object_oriented && mkdir -p out && javac -d out *.java && java -cp out PortfolioTest)
