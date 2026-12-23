# ClimbPulse and a watch, at the same time

Tools to record a pulse with [ClimbPulse](https://github.com/m-taleshi/ClimbPulse) and with a watch or a chest strap at the same time, and to compare both: over time, and beat by beat when the sensor sends every beat.

This is research software. It shows how close two devices are to each other in one session. It does not prove that either of them is right.

**This repository holds the tools and an example result, and no recordings.** Recordings are personal health data. Keep them on your computer or in a separate private repository. Git ignores their file types here.

![Heart rate over three minutes: the phone, two watches, and a chest strap fall from about 150 to 100 beats per minute](docs/example.png)

![Three plots of the difference between the phone and each reference: about 0 for Garmin and the chest strap, about 4 beats per minute for Polar](docs/example-agreement.png)

This example is the computed session of the tests, so it shows nobody's heart rate. In it, the watches follow 6 seconds later, and Polar always shows 4 beats per minute more than Garmin. The second figure shows how well the phone agrees with each of them.

## What you need

- A Mac with Xcode, an iPhone with a flash, and the source code of [ClimbPulse](https://github.com/m-taleshi/ClimbPulse)
- Python 3.10 or later, with `pip install -r requirements.txt`
- A reference:

| Reference | What it gives | Good for |
| --- | --- | --- |
| Garmin or Polar watch, during a workout | About one heart rate a second | The curve over time |
| Chest strap with Bluetooth, such as Polar H10 | Heart rate and the time between beats | Every beat, also after exercise |
| Watch that broadcasts its heart rate over Bluetooth | Heart rate | The curve over time, on the clock of the phone |
| Two fingers on the neck | A count for 15 seconds, times four | Which one is right when phone and watch disagree |

A Garmin or Polar watch also needs a key of your account. The top of [garmin.py](tools/garmin.py) and [polar.py](tools/polar.py) says how to get one and how to save it in the macOS Keychain. Do this before you record, because Polar only gives workouts that were synced after that.

## Record

1. Install the test version on the iPhone with `phone/build.sh ~/ClimbPulse`. It keeps the light of every camera frame, and listens to a Bluetooth sensor. With the timer at the top of the Measure tab, choose to record 3 minutes.
2. Wear a watch on each wrist, or only one, snug and a finger's width above the wrist bone. Start a workout on every watch and leave it running until the end. Without one, a watch only stores a value every few minutes. Choose one without Auto Pause, such as Cardio, because you sit still while the phone records.
3. Record with the phone while you sit still, before and right after the exercise. Movement disturbs the light in the finger. To count by hand as well, count the beats at your neck from 2:30 to 2:15 left, and write the number down.
4. Save the workout on every watch, and sync it with Garmin Connect or Polar Flow.

## Compare

Every day has its own folder, named after the date. It can be anywhere.

```bash
replay/build.sh ~/ClimbPulse                      # the heart-rate code of the app, as it is now
python3 tools/phone.py ~/recordings/2026-12-22    # raw recordings from the connected iPhone
python3 tools/garmin.py ~/recordings/2026-12-22   # heart rate of a Garmin watch
python3 tools/polar.py ~/recordings/2026-12-22    # heart rate of a Polar watch
python3 tools/compare.py ~/recordings/2026-12-22  # differences, and a figure for each recording and for the day
```

`compare.py` runs the app's own code again on every recording. So a change in the app can be checked with old recordings.

## Files of a day

| File | Content |
| --- | --- |
| `phone/<time>.csv` | First line: the result in the app. Then every camera frame: time, mean red and green, whether the app was measuring, the live heart rate, and the state of the flash and the camera. `<time>` is the end of the recording in UTC |
| `phone/<time>.sensor.csv` | What a Bluetooth sensor sent meanwhile. Some watches connect without sending a heart rate, then it is 0 |
| `watch/garmin.csv`, `watch/polar.csv` | Heart rate around the recordings, from the workout. Garmin also has values of the day |
| `watch/original/` | The files of Garmin and Polar. They also hold your route and your profile, so never share them |
| `results/<time>.png` | The heart rate over time. The figures can be drawn again at any time |
| `results/agreement.png` | A Bland-Altman plot of all recordings of the day: the difference between the phone and each reference against the mean of both, one point for every 10 seconds |

`clock` is always in seconds since 1970, `time` is the clock of the camera.

## Good to know

- A watch smooths its heart rate and follows some seconds later. The table shows the difference at the same time, and with the delay at which the differences vary least.
- The limits of agreement describe the recordings of one day. The points of a recording depend on each other, so the limits say nothing about other people or other days.
- A watch can lose the pulse during exercise and show a wrong heart rate for a while afterwards. Wear a second one, or count at the neck.
- With two watches, it also shows how far they are from each other at the same time. When they disagree, the phone cannot be close to both.
- The clocks of a phone and a watch can differ by about a second. Over Bluetooth there is only the clock of the phone.
- `python3 -m unittest discover tests` checks the tools with a computed session.
