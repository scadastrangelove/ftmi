import AppKit
import ApplicationServices
import Foundation

let logicBundleID = "com.apple.logic10"
func logicProcess() -> NSRunningApplication? {
    NSRunningApplication.runningApplications(withBundleIdentifier: logicBundleID)
        .first { !$0.isTerminated && $0.isFinishedLaunching && $0.activationPolicy == .regular }
}

func status() -> [String:Any] {
    var result: [String:Any] = [
        "macOS": ProcessInfo.processInfo.operatingSystemVersionString,
        "accessibility": AXIsProcessTrusted(),
        "logicRunning": false, "bundleID": logicBundleID
    ]
    if let app = logicProcess() {
        result["logicRunning"] = true
        result["pid"] = Int(app.processIdentifier)
        if let appURL = app.bundleURL, let info = Bundle(url: appURL) {
            result["version"] = info.object(forInfoDictionaryKey:"CFBundleShortVersionString") as? String
        }
    }
    return result
}
