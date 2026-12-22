#!/bin/zsh
# Builds the replay with the heart-rate code of ClimbPulse, as it is in that folder now.
#
#     replay/build.sh [folder of ClimbPulse]      without one: ClimbPulse next to this repository
set -e
here=${0:a:h}
app=${1:-$here/../../ClimbPulse}
[[ -d $app/ClimbPulse/Capture ]] || { echo "ClimbPulse is not in $app. Give its folder: replay/build.sh <folder>"; exit 1 }
rm -rf $here/build && mkdir -p $here/build/app
# From a copy, because a cloud drive can touch the files while they compile.
cp $app/ClimbPulse/Capture/{ButterworthFilter,StairTestMethod,PPGProcessor,PulseReader,PulseRecorder}.swift \
   $app/ClimbPulse/Models/{PPGSample,Measurement,Activity,ActivityTest,RecordingLabel,Comparison,MeasurementSummary}.swift $here/build/app/
swiftc -O -suppress-warnings -swift-version 5 -default-isolation MainActor -o $here/build/replay $here/main.swift $here/build/app/*.swift
changes=$(git -C $app status --porcelain -- ClimbPulse)
echo "Built with ClimbPulse $(git -C $app rev-parse --short HEAD)${changes:+ and changes that are not committed yet}"
