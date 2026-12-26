set -eu
src=../foot-review/F01.png
for pair in front:1 inner:612 back:1208; do
    sips -c 887 566 --cropOffset 0 "${pair##*:}" "$src" --out "input/${pair%:*}.png" >/dev/null
done
