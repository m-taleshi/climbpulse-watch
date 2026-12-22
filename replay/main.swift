import Foundation

// Runs the heart-rate code of ClimbPulse again on a raw recording of the test version.
//
// In:  the file, and the stage "before" or "after". The stage only decides which settings are tried first.
// Out: live,<camera time>,<bpm>,<quality>,<light>
//          what the app shows, once a second
//      part,<camera time>,<bpm>,<quality>,<light>,<bpm>,<quality>
//          the result of the 30 seconds that end here, every 5 seconds, then the beat count in green light alone

let rows = try String(contentsOfFile: CommandLine.arguments[1], encoding: .utf8).split(separator: "\n").dropFirst(2)
let isAfter = CommandLine.arguments.count > 2 && CommandLine.arguments[2] == "after"
let settings: [StairTestMethod.Settings] = isAfter ? [.after, .before] : [.before, .after]

let frames = rows.compactMap { row -> PulseRecorder.Frame? in
    let values = row.split(separator: ",", omittingEmptySubsequences: false)
    guard values.count > 3, values[3] == "1",
          let time = Double(values[0]), let red = Double(values[1]), let green = Double(values[2]) else { return nil }
    let frame = PulseRecorder.Frame(timestamp: time, red: red, green: green)
    return frame.showsFinger ? frame : nil
}
guard let first = frames.first?.timestamp, let last = frames.last?.timestamp else { exit(0) }

let reader = PulseReader()
let counter = PPGProcessor()

func text(_ bpm: Double?, _ quality: SignalQuality?) -> String {
    "\(bpm.map { String(format: "%.2f", $0) } ?? ""),\(quality?.rawValue ?? "")"
}

for second in stride(from: 10.0, through: last - first, by: 1) {
    let end = first + second
    let seen = frames.filter { $0.timestamp <= end && $0.timestamp > end - 31 }
    let live = reader.reading(of: seen, trying: settings, lastSeconds: 10)
    print("live,\(end),\(text(live?.bpm, live?.quality)),\(live.map { "\($0.light)" } ?? "")")

    guard second >= 30, Int(second) % 5 == 0 else { continue }
    let part = seen.filter { $0.timestamp > end - 30 }
    let result = reader.reading(of: part, trying: settings)
    let count = counter.reading(of: part.samples(of: .green))
    print("part,\(end),\(text(result?.bpm, result?.quality)),\(result.map { "\($0.light)" } ?? ""),\(text(count?.bpm, count?.quality))")
}
