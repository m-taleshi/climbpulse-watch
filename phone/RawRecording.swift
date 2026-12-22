//
//  RawRecording.swift
//  Only in the test version of ClimbPulse.
//
//  Keeps the light of every camera frame of a recording, and what a heart-rate sensor sent meanwhile.
//  tools/phone.py copies the files from the phone.
//

import AVFoundation

struct RawRecording {
    private let begin = Date.now.timeIntervalSince1970
    private var rows: [String] = []
    
    mutating func add(_ frame: PulseRecorder.Frame, _ recorder: PulseRecorder) {
        let isMeasuring = recorder.phase == .measuring || recorder.isOver
        let clock = String(format: "%.3f", Date.now.timeIntervalSince1970)
        rows.append("\(frame.timestamp),\(frame.red),\(frame.green),\(isMeasuring ? 1 : 0),\(recorder.liveReading?.bpm ?? 0),\(PulseCamera.state),\(clock)")
    }
    
    func save(_ recorder: PulseRecorder) {
        guard !rows.isEmpty else { return }
        let result = switch recorder.phase {
        case .finished(let measurement): "finished,\(measurement.bpm),\(measurement.quality.rawValue),\(measurement.duration)"
        case .failed(let problem): "failed,\(problem),,"
        default: "cancelled,,,"
        }
        let stage = recorder.stage.map { "\($0)" } ?? "single"
        write(["\(result),\(stage)", "time,red,green,measuring,live,torch,iso,exposure,mode,redGain,clock"] + rows, as: "csv")
        
        let sensor = HeartRateSensors.shared.lines(since: begin - 30)
        if !sensor.isEmpty { write(["clock,sensor,bpm,intervals"] + sensor, as: "sensor.csv") }
    }
    
    /// The files of one recording are named after its end, in UTC.
    private func write(_ lines: [String], as type: String) {
        let folder = URL.cachesDirectory.appending(path: "RawPulse")
        try? FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        let name = Date.now.ISO8601Format().replacingOccurrences(of: ":", with: "-")
        try? lines.joined(separator: "\n").write(to: folder.appending(path: "\(name).\(type)"), atomically: true, encoding: .utf8)
    }
}

extension AVCaptureDevice {
    /// Flash, sensitivity, exposure in seconds, exposure mode, and the gain of red, as in the header above.
    nonisolated var state: String {
        "\(isTorchActive ? torchLevel : 0),\(iso),\(exposureDuration.seconds),\(exposureMode.rawValue),\(deviceWhiteBalanceGains.redGain)"
    }
}
