#!/bin/bash
# runs on the server: for each clip name given, render /opt/exp-editor/gen/<c>.json using pub dir /opt/exp-editor/gen/pub_<c>
cd /opt/exp-editor/remotion
for c in "$@"; do
  PUBLIC_DIR=/opt/exp-editor/gen/pub_$c PATH=/opt/exp-editor/node/bin:$PATH CONC=3 node render.mjs /opt/exp-editor/gen/$c.json /opt/exp-editor/gen/$c.mp4 1 > /opt/exp-editor/gen/$c.log 2>&1
done
echo done > /opt/exp-editor/gen/DONE
