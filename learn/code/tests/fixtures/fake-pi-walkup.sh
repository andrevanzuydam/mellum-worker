#!/bin/sh
# Ask git and npm which project this workspace belongs to.
printf 'def add(a, b):\n    return a + b\n' > add.py
git rev-parse --show-toplevel > git-top.txt 2>/dev/null || echo none > git-top.txt
npm prefix > npm-prefix.txt 2>/dev/null
