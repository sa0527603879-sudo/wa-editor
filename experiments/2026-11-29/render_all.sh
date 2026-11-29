set -o pipefail
for l in luxury-minimal viral-bold cinematic; do
  cd /home/user/wa-editor/render
  t0=$(date +%s)
  if node scripts/render.mjs /tmp/claude-0/-home-user-wa-editor/4eef12a1-ae4c-50db-9285-ec39c74ca7ee/scratchpad/styles/$l.json /tmp/claude-0/-home-user-wa-editor/4eef12a1-ae4c-50db-9285-ec39c74ca7ee/scratchpad/styles/$l.raw.mp4 /tmp/claude-0/-home-user-wa-editor/4eef12a1-ae4c-50db-9285-ec39c74ca7ee/scratchpad/styles/public > /tmp/claude-0/-home-user-wa-editor/4eef12a1-ae4c-50db-9285-ec39c74ca7ee/scratchpad/styles/$l.log 2>&1; then
    echo "$l rendered in $(($(date +%s)-t0)) s"
    cd /home/user/wa-editor && python3 -c "
from pathlib import Path
from editor.podcast.run import master, sheet
master(Path('/tmp/claude-0/-home-user-wa-editor/4eef12a1-ae4c-50db-9285-ec39c74ca7ee/scratchpad/styles/$l.raw.mp4'), Path('/tmp/claude-0/-home-user-wa-editor/4eef12a1-ae4c-50db-9285-ec39c74ca7ee/scratchpad/styles/$l.mp4')); sheet(Path('/tmp/claude-0/-home-user-wa-editor/4eef12a1-ae4c-50db-9285-ec39c74ca7ee/scratchpad/styles/$l.mp4'), Path('/tmp/claude-0/-home-user-wa-editor/4eef12a1-ae4c-50db-9285-ec39c74ca7ee/scratchpad/styles/$l.sheet.jpg'), n=8)" && echo "$l mastered"
  else
    echo "$l FAILED: $(grep -m1 -iE 'error|Error' /tmp/claude-0/-home-user-wa-editor/4eef12a1-ae4c-50db-9285-ec39c74ca7ee/scratchpad/styles/$l.log | cut -c1-200)"
  fi
done
echo ALLDONE
