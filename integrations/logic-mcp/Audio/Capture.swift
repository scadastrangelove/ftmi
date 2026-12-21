import Foundation
import AVFoundation
import ScreenCaptureKit
import CoreGraphics

struct Problem: Error, CustomStringConvertible {
    let description: String
    init(_ text: String) {description = text}
}

// No screen output is registered. Capture only the requested Logic process.
// Translate packet timestamps into an offset from the MIDI scheduler's clock.
final class Writer: NSObject, SCStreamOutput, SCStreamDelegate {
    let queue = DispatchQueue(label: "FTMI.LogicAudio",qos:.userInteractive)
    var file: AVAudioFile?
    var firstTime: Double?
    var problem: String?
    var frames: Int64 = 0
    var dropped = 0
    var gaps=[[Double]]()
    var lastEnd: Double?
    let url: URL
    init(_ url: URL) { self.url = url }
    func stream(_ stream: SCStream, didStopWithError error: Error) {
        queue.async {self.problem = error.localizedDescription}
    }
    func stream(_ stream: SCStream, didOutputSampleBuffer sample: CMSampleBuffer, of type: SCStreamOutputType) {
        guard type == .audio, sample.isValid, sample.numSamples > 0, problem == nil,
              let desc = sample.formatDescription
        else {return}
        let format = AVAudioFormat(cmAudioFormatDescription: desc)
        do {
            if file == nil {
                let settings: [String:Any] = [AVFormatIDKey: kAudioFormatLinearPCM,
                    AVSampleRateKey: format.sampleRate, AVNumberOfChannelsKey: Int(format.channelCount),
                    AVLinearPCMBitDepthKey: 24, AVLinearPCMIsFloatKey: false, AVLinearPCMIsBigEndianKey:false]
                file = try AVAudioFile(forWriting: url, settings: settings, commonFormat: format.commonFormat,
                                       interleaved: format.isInterleaved)
            }
            try sample.withAudioBufferList { list, _ in
                guard let pcm = AVAudioPCMBuffer(pcmFormat:format, bufferListNoCopy: UnsafePointer(list.unsafeMutablePointer))
                else {throw Problem("Unsupported audio format.")}
                let t = sample.presentationTimeStamp.seconds
                if firstTime == nil {firstTime=t}
                if let end = lastEnd, abs(t-end) > 0.003 {
                    dropped += 1
                    if gaps.count<256 {gaps.append([Double(frames)/format.sampleRate,t-end,t])}
                }
                lastEnd=t+Double(sample.numSamples)/format.sampleRate
                try file?.write(from:pcm)
                frames += Int64(pcm.frameLength)
            }
        } catch { problem=String(describing:error) }
    }
}

@main struct Capture {
    static func send(_ value:[String:Any]) throws {
        FileHandle.standardOutput.write(try JSONSerialization.data(withJSONObject:value))
        FileHandle.standardOutput.write(Data([10]))
    }
    static func main() async {
        do {
            let activity=ProcessInfo.processInfo.beginActivity(options:[.userInitiatedAllowingIdleSystemSleep,.latencyCritical],reason:"Record Logic audio")
            defer {ProcessInfo.processInfo.endActivity(activity)}
            let args=CommandLine.arguments
            guard args.count==4, let pid=Int32(args[1]),let seconds=Double(args[2]),(0.1...100).contains(seconds),
                  !FileManager.default.fileExists(atPath:args[3]) else {throw Problem("Expected Logic PID, seconds and an unused WAV path.")}
            guard CGPreflightScreenCaptureAccess() else {
                throw Problem("Screen Recording access is required by macOS for application audio.")
            }
            let content=try await SCShareableContent.excludingDesktopWindows(true,onScreenWindowsOnly:false)
            guard let logic=content.applications.first(where: {$0.processID==pid && $0.bundleIdentifier=="com.apple.logic10"}),
                  let display=content.displays.first else {throw Problem("Logic is not available for application audio capture.")}
            let filter=SCContentFilter(display:display,including:[logic],exceptingWindows:[])
            let config=SCStreamConfiguration()
            config.width=16
            config.height=16
            config.minimumFrameInterval=CMTime(value:1,timescale:2)
            config.queueDepth=8
            config.capturesAudio=true
            config.sampleRate=48000
            config.channelCount=2
            let writer=Writer(URL(fileURLWithPath:args[3]))
            let stream=SCStream(filter:filter,configuration:config,delegate:writer)
            try stream.addStreamOutput(writer,type:.audio,sampleHandlerQueue:writer.queue)
            try await stream.startCapture()
            for _ in 0..<150 {
                let current=writer.queue.sync { writer.lastEnd ?? 0 }
                if abs(current-ProcessInfo.processInfo.systemUptime)<0.14 {break}
                try await Task.sleep(nanoseconds:10_000_000)
            }
            try send(["ready":true,"uptime":ProcessInfo.processInfo.systemUptime])
            try await Task.sleep(nanoseconds: UInt64(seconds*1e9))
            try await stream.stopCapture()
            try writer.queue.sync {
                writer.file=nil
                if let problem=writer.problem {throw Problem(problem)}
                guard let start=writer.firstTime,writer.frames>0 else {throw Problem("No audio buffers received from Logic.")}
                try send(["frames":writer.frames,"start":start,"discontinuities":writer.dropped,"gaps":writer.gaps])
            }
        } catch {
            try? send(["error":String(describing:error)])
            exit(1)
        }
    }
}
