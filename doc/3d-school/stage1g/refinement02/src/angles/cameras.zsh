# All targets use mesh-local coordinates. Azimuth is measured from +Z, so +X is 90°.
function renderOneView {
    node "$src/decode.mjs" "$model" "$digest" | "$run/render" "$@"
}
function renderDetails {
    renderOneView nose    1200 600 2 90    0 .106 .289 .514  .002 nose
    renderOneView nose55  1200 600 2 145   0 .106 .259 .514  .002 nose
    renderOneView left    1200 600 2 77  -14 .165 .118 .478  .152 cheek
    renderOneView right   1200 600 2 103 -14 .165 .118 .478 -.152 cheek
}
function renderFaces {
    renderOneView front 1380 1438 2 90  0 .765 .045 .652 0 face
    renderOneView m45    890 675  3 45  0 .546 .045 .586 0 face
    renderOneView p45    890 675  3 135 0 .546 .045 .586 0 face
    renderOneView m80    890 675  3 10  0 .546 .045 .586 0 face
    renderOneView p80    890 675  3 170 0 .546 .045 .586 0 face
}
