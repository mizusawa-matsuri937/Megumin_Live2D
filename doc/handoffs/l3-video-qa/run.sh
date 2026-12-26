#!/bin/bash
# Rebuild the QA workspace from source. No production DB, log or .env is copied.
set -eu
qa=$(cd "$(dirname "$0")" && pwd)
cd "$qa/../../.."
work=$(mktemp -d /private/tmp/l3-verify.XXXXXX)
echo "QA root $work"
mkdir -p "$work/media" "$work/integrated"
cp -R "$qa" "$work/qa"
S=Megumin_Live2D_Studio
P=Megumin_Desktop_Pet
export DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer
rsync -aR --exclude '__pycache__' "$P"/{Sources,Tests,Resources,Package.swift} "$S"/{*.py,index.html,js,tests,assets,config,prompts,style.css,vendor,data/knowledge} "$work/integrated/"
mkdir -p "$work/integrated/$S/logs"
for path in Megumin_Live_Playground classified models; do
    ln -s "$PWD/$path" "$work/integrated/$path"
done
cp "$qa"/{SelfLoop,LocalChecks,LongBudget}.swift "$work/integrated/$P/Tests/MeguminDesktopPetTests/"
cd "$work/qa"
bash makeclips.sh
bash make-player.sh
swift test --package-path "../integrated/$P" --filter LongBudget
bash samples.sh
bash samples.sh --panel
