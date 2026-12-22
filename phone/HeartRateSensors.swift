//
//  HeartRateSensors.swift
//  Only in the test version of ClimbPulse.
//
//  Listens to every nearby sensor that sends its heart rate with the standard Bluetooth service: a chest
//  strap, or a watch that broadcasts. Every value is kept with the time of the phone.
//

import CoreBluetooth
import SwiftUI

@Observable
final class HeartRateSensors: NSObject, CBCentralManagerDelegate, CBPeripheralDelegate {
    static let shared = HeartRateSensors()
    
    /// For the screen: which sensor is connected, and its last value.
    private(set) var status = "Sensor: not connected"
    /// Time in seconds since 1970, name, beats per minute, and the times between beats in milliseconds.
    @ObservationIgnored private var values: [(time: TimeInterval, line: String)] = []
    @ObservationIgnored private var central: CBCentralManager?
    @ObservationIgnored private var sensors: [UUID: CBPeripheral] = [:]
    
    private let service = CBUUID(string: "180D")
    private let measurement = CBUUID(string: "2A37")
    /// Weaker signals come from somebody else in the building.
    private let weakestSignal = -70
    private let mostValues = 20_000
    
    func start() {
        if central == nil { central = CBCentralManager(delegate: self, queue: .main) }
    }
    
    func lines(since start: TimeInterval) -> [String] {
        values.filter { $0.time >= start }.map(\.line)
    }
    
    // MARK: - Connection
    
    func centralManagerDidUpdateState(_ central: CBCentralManager) {
        guard central.state == .poweredOn else { status = "Sensor: Bluetooth is off"; return }
        status = "Sensor: searching"
        for sensor in central.retrieveConnectedPeripherals(withServices: [service]) { connect(sensor) }
        central.scanForPeripherals(withServices: [service])
    }
    
    func centralManager(_ central: CBCentralManager, didDiscover sensor: CBPeripheral, advertisementData: [String: Any], rssi: NSNumber) {
        if (weakestSignal..<0).contains(rssi.intValue) { connect(sensor) }
    }
    
    func centralManager(_ central: CBCentralManager, didConnect sensor: CBPeripheral) {
        status = "\(sensor.name ?? "Sensor"): connected"
        sensor.discoverServices([service])
    }
    
    func centralManager(_ central: CBCentralManager, didDisconnectPeripheral sensor: CBPeripheral, error: (any Error)?) {
        status = "\(sensor.name ?? "Sensor"): connection lost"
        central.connect(sensor)
    }
    
    func centralManager(_ central: CBCentralManager, didFailToConnect sensor: CBPeripheral, error: (any Error)?) {
        sensors[sensor.identifier] = nil
    }
    
    func peripheral(_ sensor: CBPeripheral, didDiscoverServices error: (any Error)?) {
        for found in sensor.services ?? [] where found.uuid == service {
            sensor.discoverCharacteristics([measurement], for: found)
        }
    }
    
    func peripheral(_ sensor: CBPeripheral, didDiscoverCharacteristicsFor service: CBService, error: (any Error)?) {
        for found in service.characteristics ?? [] where found.uuid == measurement {
            sensor.setNotifyValue(true, for: found)
        }
    }
    
    private func connect(_ sensor: CBPeripheral) {
        guard sensors[sensor.identifier] == nil else { return }
        sensors[sensor.identifier] = sensor
        sensor.delegate = self
        central?.connect(sensor)
    }
    
    // MARK: - Values
    
    func peripheral(_ sensor: CBPeripheral, didUpdateValueFor characteristic: CBCharacteristic, error: (any Error)?) {
        guard characteristic.uuid == measurement, let data = characteristic.value,
              let (bpm, intervals) = Self.heartRate(in: [UInt8](data)) else { return }
        let time = Date.now.timeIntervalSince1970
        let name = (sensor.name ?? "Sensor").replacingOccurrences(of: ",", with: " ")
        let between = intervals.map { String(format: "%.1f", $0) }.joined(separator: ";")
        values.append((time, "\(String(format: "%.3f", time)),\(name),\(bpm),\(between)"))
        if values.count > mostValues { values.removeFirst(mostValues / 4) }
        status = "\(name): \(bpm)" + (intervals.isEmpty ? "" : " with the time of every beat")
    }
    
    /// Reads the Heart Rate Measurement of the Bluetooth standard.
    /// - Returns: Beats per minute, and the times between beats in milliseconds if the sensor sends them.
    private static func heartRate(in data: [UInt8]) -> (bpm: Int, intervals: [Double])? {
        guard data.count >= 2 else { return nil }
        let (isLong, hasEnergy, hasIntervals) = (data[0] & 1 != 0, data[0] & 8 != 0, data[0] & 16 != 0)
        func number(at index: Int) -> Int { index + 1 < data.count ? Int(data[index]) | Int(data[index + 1]) << 8 : 0 }
        let bpm = isLong ? number(at: 1) : Int(data[1])
        let first = 1 + (isLong ? 2 : 1) + (hasEnergy ? 2 : 0)
        // The standard counts in 1/1024 of a second.
        let intervals = hasIntervals ? stride(from: first, to: data.count - 1, by: 2).map { Double(number(at: $0)) / 1.024 } : []
        return (bpm, intervals)
    }
    
    nonisolated deinit {}
}

/// Shows at the edge of the screen whether a sensor is connected.
struct SensorStatus: View {
    var body: some View {
        Text(HeartRateSensors.shared.status)
            .font(.footnote.monospacedDigit())
            .padding(.horizontal, 12)
            .padding(.vertical, 6)
            .background(.thinMaterial, in: .capsule)
            .allowsHitTesting(false)
            .onAppear { HeartRateSensors.shared.start() }
    }
}
