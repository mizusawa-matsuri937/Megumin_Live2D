#!/bin/bash
set -eu
cd "$(dirname "$0")/../media"
n=0
for phrase in '小心，敌人躲在石桥下面。' '明天早上七点，记得带上蓝色雨伞。' '别去！' '本集完全没有提到安娜。' '请走到木门前面，往左拐，等到清晨七点，再拿起蓝色的雨伞，沿着河边的小路一直向前走。'; do
n=$((n+1))
say -v Tingting -o "line$n.aiff" "$phrase"
ffmpeg -nostdin -y -loglevel error -i "line$n.aiff" -ar 16000 -ac 1 -f s16le "line$n.pcm"
done
ffmpeg -nostdin -y -loglevel error -f lavfi -i color=c=0x132941:s=896x504:r=15:d=16 -i line2.aiff -filter_complex '[1:a]adelay=5600:all=1,apad=whole_dur=16[a];[0:v]drawbox=x=60:y=240:w=776:h=8:c=0x5dabba:t=fill[v]' -map '[v]' -map '[a]' -threads 2 -c:v libx264 -pix_fmt yuv420p -c:a aac -t 16 L3Fixture.mp4
wc -c *.pcm
ffmpeg -nostdin -y -loglevel error -ss 5.05 -i L3Fixture.mp4 -vf scale=320:180 -r 5 -threads 2 -c:v libvpx -deadline realtime -cpu-used 7 -b:v 100k -c:a libopus -ar 48000 -ac 2 -t 10 L3Fixture.webm
