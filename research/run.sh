#!/bin/bash
# Research queue for the GitHub job. Outputs go to trader/research/ (committed). Edit and push to rerun. Run 2026-12-16a (Addendum 37: macro source probe only)
set -x
O=trader/research; mkdir -p $O/env37
python research/probe37.py $O/env37/probe.txt
