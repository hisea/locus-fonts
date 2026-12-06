#!/bin/sh
# Let build plans override the terminal hook depths (hook/ahook/shook) through
# metricOverride, like archDepth. Idempotent; run from the repo root.
f=iosevka/packages/param/src/metric-override.mjs
grep -q '"ahook",' "$f" || sed -i.bak 's/	"smallArchDepth",/	"smallArchDepth",\
	"hook",\
	"ahook",\
	"shook",/' "$f"
rm -f "$f.bak"
