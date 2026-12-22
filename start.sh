#!/bin/sh
# Run "sh start.sh" to calculate the laptop study, or "sh start.sh my-study" for another one.
# The first start sets the program up in this folder and needs an internet connection.
set -e
cd "$(dirname "$0")"
study="${1:-studies/laptop}"
if [ ! -f .venv/ready ]; then
  echo "Setting up. This takes about a minute and happens only once."
  python3 -m venv .venv
  .venv/bin/python -m pip install --quiet --disable-pip-version-check .
  touch .venv/ready
fi
.venv/bin/python -m lca run "$study"
.venv/bin/python -m lca excel "$study"
.venv/bin/python -m lca report "$study"
echo "Open out/$(basename "$study")/report.html in a browser."
