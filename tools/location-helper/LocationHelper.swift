import Foundation
import CoreLocation

final class LocationDelegate: NSObject, CLLocationManagerDelegate {
    private func emit(_ payload: [String: Any]) {
        if let data = try? JSONSerialization.data(withJSONObject: payload, options: []) {
            FileHandle.standardOutput.write(data)
            FileHandle.standardOutput.write("\n".data(using: .utf8)!)
        }
    }

    private func statusLabel(_ status: CLAuthorizationStatus) -> String {
        switch status {
        case .notDetermined: return "not_determined"
        case .restricted: return "restricted"
        case .denied: return "denied"
        case .authorizedAlways: return "authorized_always"
        case .authorizedWhenInUse: return "authorized_when_in_use"
        @unknown default: return "unknown"
        }
    }

    func locationManagerDidChangeAuthorization(_ manager: CLLocationManager) {
        let status = manager.authorizationStatus
        emit(["auth": statusLabel(status)])
    }

    func locationManager(_ manager: CLLocationManager, didFailWithError error: Error) {
        emit(["error": error.localizedDescription])
    }

    func locationManager(_ manager: CLLocationManager, didUpdateLocations locations: [CLLocation]) {
        guard let loc = locations.last else { return }
        let coord = loc.coordinate
        emit([
            "lat": coord.latitude,
            "lon": coord.longitude,
            "alt_m": loc.altitude,
        ])
    }
}

let delegate = LocationDelegate()
let manager = CLLocationManager()
manager.delegate = delegate

let status = manager.authorizationStatus
if status == .notDetermined {
    manager.requestWhenInUseAuthorization()
}

manager.desiredAccuracy = kCLLocationAccuracyKilometer
manager.startUpdatingLocation()

RunLoop.current.run()
