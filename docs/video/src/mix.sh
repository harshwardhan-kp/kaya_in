#!/usr/bin/env bash
set -e
cd /tmp/mv
NARR=/downloads/speech-20261206-111519-601b744d.wav
ffmpeg -y -loglevel error -i silent.mp4 -i $NARR -i bed.wav -i sfx.wav -filter_complex \
"[1:a]aresample=44100,pan=stereo|c0=c0|c1=c0,loudnorm=I=-16:TP=-1.5:LRA=7,asplit=2[n][nsc];\
[2:a]volume=0.9[bed];[bed][nsc]sidechaincompress=threshold=0.015:ratio=10:attack=15:release=500:makeup=1[duck];\
[3:a]volume=0.55[fx];\
[n][duck][fx]amix=inputs=3:normalize=0,alimiter=limit=0.93,afade=t=out:st=129.2:d=1.6[a]" \
-map 0:v -map "[a]" -c:v copy -c:a aac -b:a 192k -shortest final.mp4
ffprobe -v error -show_entries format=duration -of csv=p=0 final.mp4
