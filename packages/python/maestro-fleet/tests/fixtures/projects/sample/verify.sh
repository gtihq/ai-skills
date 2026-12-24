#!/bin/bash
# Sample check: passes when the branch has commits on top of BASE.
[ -n "$(git log --format=%h $BASE..HEAD)" ] && echo "RESULT checks-pass" || echo "RESULT no-commits"
