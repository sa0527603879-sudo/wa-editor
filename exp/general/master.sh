#!/bin/bash
# two-pass loudnorm master, 540p: master.sh clip...
cd /opt/exp-editor/gen
for c in "$@"; do
  J=$(ffmpeg -hide_banner -nostats -i $c.mp4 -af alimiter=limit=0.9,loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json -vn -f null - 2>&1 | sed -n '/^{/,/^}/p')
  mi=$(echo "$J"|grep input_i|grep -o '[-0-9.]*'|head -1); mt=$(echo "$J"|grep input_tp|grep -o '[-0-9.]*'|head -1); ml=$(echo "$J"|grep input_lra|grep -o '[-0-9.]*'|head -1); mo=$(echo "$J"|grep input_thresh|grep -o '[-0-9.]*'|head -1)
  ffmpeg -v error -y -i $c.mp4 -vf scale=540:-2 -af "alimiter=limit=0.9,loudnorm=I=-14:TP=-1.5:LRA=11:measured_I=$mi:measured_TP=$mt:measured_LRA=$ml:measured_thresh=$mo:linear=true" -ar 44100 -c:v libx264 -crf 25 -preset veryfast -c:a aac -b:a 128k m_$c.mp4
done
