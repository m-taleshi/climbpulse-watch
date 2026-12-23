#!/bin/zsh
# Builds the test version of ClimbPulse and installs it on the connected iPhone.
#
#     phone/build.sh [folder of ClimbPulse]      without one: ClimbPulse next to this repository
#
# It keeps the light of every camera frame, goes on when the finger slips for less than 3 seconds, and listens to a
# Bluetooth heart-rate sensor. Choose the length of a recording with the timer on the Measure tab.
# It takes the place of the normal app and keeps the saved measurements. To go back, run the normal app from Xcode.
set -e
here=${0:a:h}
app=${1:-$here/../../ClimbPulse}
[[ -d $app/ClimbPulse.xcodeproj ]] || { echo "ClimbPulse is not in $app. Give its folder: phone/build.sh <folder>"; exit 1 }
work=$(mktemp -d)
trap "rm -rf $work" EXIT

rsync -a --exclude .git --exclude docs --exclude .build $app/ $work/app/
cp $here/{RawRecording,HeartRateSensors}.swift $work/app/ClimbPulse/Capture/
(cd $work/app && patch -p1 --silent < $here/hooks.patch)

phone=$(cd $here/../tools && python3 -c "import phone; print(phone.connected_iphone())")
xcodebuild -quiet -project $work/app/ClimbPulse.xcodeproj -scheme ClimbPulse -configuration Release \
    -destination generic/platform=iOS -derivedDataPath $work/build -allowProvisioningUpdates \
    'INFOPLIST_KEY_NSBluetoothAlwaysUsageDescription=This test version reads the heart rate of your watch or chest strap, to compare it with the camera.' \
    build
xcrun devicectl device install app --device $phone $work/build/Build/Products/Release-iphoneos/ClimbPulse.app
