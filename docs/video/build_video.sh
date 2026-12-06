#!/usr/bin/env bash
# Assemble the Foreman demo video from captured dashboard states.
set -e
cd /tmp/work
FPS=30
mkdir -p seg

# seg <name> <img> <rawdur> <zexpr> <xexpr> <yexpr> [caption]
seg() {
  local name=$1 img=$2 dur=$3 z=$4 x=$5 y=$6 cap=${7:-}
  local frames=$(python3 -c "print(int($dur*$FPS))")
  local filter="[0:v]zoompan=z='$z':x='$x':y='$y':d=$frames:s=1600x900:fps=$FPS[v]"
  if [ -n "$cap" ]; then
    filter="$filter;[1:v]format=rgba,fade=t=in:st=0.3:d=0.5:alpha=1,fade=t=out:st=$(python3 -c "print($dur-0.9)"):d=0.6:alpha=1[c];[v][c]overlay=0:0[o]"
  else
    filter="$filter;[v]null[o]"
  fi
  if [ -n "$cap" ]; then
    ffmpeg -y -loglevel error -loop 1 -framerate $FPS -i "$img" -loop 1 -framerate $FPS -i "$cap" \
      -filter_complex "$filter" -map "[o]" -t $dur -r $FPS -pix_fmt yuv420p -c:v libx264 -preset medium -crf 18 "seg/$name.mp4"
  else
    ffmpeg -y -loglevel error -loop 1 -framerate $FPS -i "$img" \
      -filter_complex "$filter" -map "[o]" -t $dur -r $FPS -pix_fmt yuv420p -c:v libx264 -preset medium -crf 18 "seg/$name.mp4"
  fi
  echo "seg/$name.mp4"
}

# zoom helper expressions use on (output frame number) and total frames inline
seg s1 vid/card-title.png 5.8 "1+0.06*on/174" "iw/2-(iw/zoom/2)" "ih/2-(ih/zoom/2)"
seg s2 vid/01-empty.png 13.3 "1+0.13*on/399" "iw/2-(iw/zoom/2)+((iw*0.28)*on/399)" "ih/2-(ih/zoom/2)-((ih*0.30)*on/399)" vid/cap-problem.png
seg s3 vid/03-fold.png 18.1 "1+0.16*on/543" "iw/2-(iw/zoom/2)" "(ih*0.30)-(ih*0.30)/zoom" vid/cap-run.png
seg s4 vid/02-memo-full.png 25.6 "1" "0" "750*on/768" vid/cap-memo.png
seg s5 vid/04-leveling.png 17.4 "1+0.22*on/522" "(iw*0.30)*(1-1/zoom)" "(ih*0.60)*(1-1/zoom)" vid/cap-trust.png
seg s6 vid/pad-history.png 16.3 "1+0.12*on/489" "iw/2-(iw/zoom/2)" "(ih*0.35)*(1-1/zoom)" vid/cap-history.png
seg s7a vid/05-crashed.png 5.1 "1+0.08*on/153" "iw/2-(iw/zoom/2)" "(ih*0.30)*(1-1/zoom)" vid/cap-crash.png
seg s7b vid/03-fold.png 5.0 "1.08" "iw/2-(iw/zoom/2)" "(ih*0.30)*(1-1/zoom)" vid/cap-crash.png
seg s8a vid/pad-gate-pending.png 5.5 "1+0.10*on/165" "iw/2-(iw/zoom/2)" "ih/2-(ih/zoom/2)" vid/cap-gate.png
seg s8b vid/pad-gate-approved.png 6.9 "1+0.10*on/207" "iw/2-(iw/zoom/2)" "ih/2-(ih/zoom/2)" vid/cap-gate.png
seg s9a vid/07-bravo.png 8.7 "1" "0" "180*on/261" vid/cap-close.png
seg s9b vid/card-end.png 7.0 "1+0.05*on/210" "iw/2-(iw/zoom/2)" "ih/2-(ih/zoom/2)"
