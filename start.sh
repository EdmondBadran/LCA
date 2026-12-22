#!/bin/sh
# Run "sh start.sh" to open the program in your browser.
# The first start sets it up in this folder and needs an internet connection.
set -e
cd "$(dirname "$0")"
if [ ! -f .venv/ready ]; then
  echo "Setting up. This takes a minute or two and happens only once."
  python3 -m venv .venv
  .venv/bin/python -m pip install --quiet --disable-pip-version-check .
  touch .venv/ready
fi
# Run the code in this folder, also after a newer version was unzipped over it.
PYTHONPATH=src exec .venv/bin/python -m lca app "$@"
