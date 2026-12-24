# climbpulse-watch

**One pulse. Three devices. Do they agree?** Record your pulse with a phone and a smartwatch at the same time, and get one kind of data from all of them: the heart rate of every device, on the same clock.

**[See it move on the website](https://m-taleshi.github.io/climbpulse-watch/)** · [Try it with the sample data](#compare) · [Use your own watch](docs/KEYS.md)

![A replay of three minutes right after exercise. The phone and the Polar fall together from 160 to 120 beats per minute. The Garmin shows about 95 for the first 50 seconds, and joins them after 80 seconds](docs/media/replay.gif)

This is a real recording from the sample data. The phone and the Polar stay close together. The Garmin is far lower at first, and joins them after 80 seconds. A hollow number is more than 5 beats per minute away from the phone.

- **Phone:** [ClimbPulse](https://github.com/m-taleshi/ClimbPulse) reads the pulse from a fingertip, with the camera and the flash
- **Watch:** Garmin and Polar, or a chest strap with Bluetooth
- **Here:** the tools to record, collect and compare, and [sample data](#sample-data) of real recordings

Over all three recordings of that day, the tools show how far each watch is from the phone:

![The difference between the phone and each watch for the three recordings of that day. Polar: mean -0.1, limits -1.7 to +1.4 beats per minute. Garmin: mean +5.2, limits -26.0 to +36.3](docs/example-agreement.png)

This is research software. It shows how close the devices are to each other for one person on one day. It does not prove that any of them is right.

## What you need

- A Mac with Xcode 26.1 or later, and an iPhone with a flash
- The source code of [ClimbPulse](https://github.com/m-taleshi/ClimbPulse). To put it on your own iPhone, select your team in Xcode first, as its [guide](https://github.com/m-taleshi/ClimbPulse/blob/main/docs/DEVELOPMENT.md) says
- Python 3.10 or later
- A reference:

| Reference | What it gives | Good for |
| --- | --- | --- |
| Garmin or Polar watch, during a workout | About one heart rate a second | The curve over time |
| Chest strap with Bluetooth, such as Polar H10 | Heart rate and the time between beats | Every beat, also after exercise |
| Watch that broadcasts its heart rate over Bluetooth | Heart rate | The curve over time, on the clock of the phone |
| Two fingers on the neck | A count for 15 seconds, times four | Which one is right when phone and watch disagree |

A Garmin or Polar watch also needs a key of your own account. **[Use your own watch](docs/KEYS.md)** shows how to get one. This command asks for it, and saves it in the Keychain of your Mac:

```bash
python3 tools/save_key.py garmin   # or polar
```

Do this before you record, because Polar only gives workouts that were synced after that. There is no key in this repository, and yours is never written to a file.

## Record

<img align="right" width="213" src="docs/media/app.gif" alt="ClimbPulse measures before and after an activity. A finger covers the camera, the heart rate appears, and the pulse runs below it. This is the simulator, with a computed pulse">

1. Install the test version on the iPhone with `phone/build.sh`. It keeps the light of every camera frame, and listens to a Bluetooth sensor. With the timer at the top of the Measure tab, choose to record 3 minutes.
2. Wear a watch on each wrist, or only one, snug and a finger's width above the wrist bone. Start a workout on every watch and leave it running until the end. Without one, a watch only stores a value every few minutes. Choose one without Auto Pause, such as Cardio, because you sit still while the phone records.
3. Record with the phone while you sit still, before and right after the exercise. Movement disturbs the light in the finger. To count by hand as well, count the beats at your neck from 2:30 to 2:15 left, and write the number down.
4. Save the workout on every watch, and sync it with Garmin Connect or Polar Flow.

<br clear="right">

## Compare

Try it with the sample data first. This needs a Mac with Xcode, but no phone, no watch and no key:

```bash
git clone https://github.com/m-taleshi/ClimbPulse
git clone https://github.com/m-taleshi/climbpulse-watch
cd climbpulse-watch
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
replay/build.sh                           # the heart-rate code of the app, as it is now
python3 tools/compare.py data/2026-12-23  # differences, and figures in its results folder
```

![The command compare.py runs in a terminal. It prints how far each watch is from the phone, and draws the heart rate of every device](docs/media/compare.gif)

The two repositories are next to each other here. If ClimbPulse is somewhere else, give its folder to `replay/build.sh` and `phone/build.sh`.

For your own recordings, every day has its own folder in `recordings/`, named after the date:

```bash
python3 tools/phone.py recordings/2026-12-24    # raw recordings from the connected iPhone
python3 tools/garmin.py recordings/2026-12-24   # heart rate of a Garmin watch
python3 tools/polar.py recordings/2026-12-24    # heart rate of a Polar watch
python3 tools/compare.py recordings/2026-12-24
```

Recordings are personal health data, so git ignores `recordings/`. To share a day, copy its `phone` folder and the `.csv` files of its `watch` folder to `data/`. Never copy `watch/original`. Before you commit, run `python3 tools/check_private.py`. It looks for keys and private files, also in older versions, and GitHub runs it on every pull request.

`compare.py` runs the app's own code again on every recording. So a change in the app can be checked with old recordings.

## Sample data

One person, two days. The names are the end of a recording in UTC.

| Day | Recording | What | Watch |
| --- | --- | --- | --- |
| [22.12.2026](data/2026-12-22) | `20-06-00` | Sitting, 30 seconds | Garmin fenix 6, only the values of the day |
| | `20-43-41` | Sitting, 3 minutes | Garmin fenix 6, only the values of the day |
| | `20-49-03` | Right after exercise, 3 minutes | Garmin fenix 6, only the values of the day |
| [23.12.2026](data/2026-12-23) | `10-19-40` | Sitting, 3 minutes. Phone in the left hand | Polar Vantage V2 on the left wrist, Garmin fenix 6 on the right wrist |
| | `16-10-48` | Right after exercise, 3 minutes. Phone in the right hand* | Polar Vantage V2 on the left wrist*, Garmin fenix 6 on the right wrist* |
| | `16-17-49` | 7 minutes later, 3 minutes. Phone in the right hand* | Polar Vantage V2 on the left wrist*, Garmin fenix 6 on the right wrist* |

\* Written down later from memory, so the hands of these two recordings are not certain.

The exercise on 23 December was standing up from a chair and sitting down again, to raise the heart rate quickly. On 22 December no workout was running on the watch, so there is only one value every few minutes. The Garmin was connected over Bluetooth, but did not send its heart rate, so the `.sensor.csv` files only have zeros.

## Files of a day

| File | Content |
| --- | --- |
| `phone/<time>.csv` | First line: the result in the app. Then every camera frame: time, mean red and green, whether the app was measuring, the live heart rate, and the state of the flash and the camera. `<time>` is the end of the recording in UTC |
| `phone/<time>.sensor.csv` | What a Bluetooth sensor sent meanwhile. Some watches connect without sending a heart rate, then it is 0 |
| `watch/garmin.csv`, `watch/polar.csv` | The same three columns for every watch: `clock`, `bpm`, and `source`. The source is `activity` for a workout, about one value a second, or `day` for the values that Garmin stores all day |
| `watch/original/` | The files of Garmin and Polar. They also hold your route and your profile, so never share them. Git ignores them |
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
- `python3 docs/recordings.py` writes the data of the website again, after the recordings or the app have changed.

## License

The code has the [MIT license](LICENSE), like ClimbPulse. The sample data has the [CC BY 4.0 license](data/LICENSE), so you can use it when you name the source. The fonts of the website have [their own](docs/fonts/OFL.txt).

This is an independent project. It is not made or endorsed by Garmin or Polar, and their names belong to them. The heart rates of the watches in the sample data come from Garmin Connect and Polar Flow. Garmin gives a personal key only for your own data and not for commercial use.
