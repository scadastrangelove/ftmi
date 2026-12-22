// Isolate one Apple Sampler instance per patch. No hardware output or MIDI port is opened.
import AVFoundation
import Foundation

private enum Problem: Error {case invalidJob, invalidAudio, incompleteRender, silence}
private struct Job: Decodable {
    let patch: String?
    let program: Int?
    let drums: Bool?
    let events: [[Int]]?
    let frames: Int
    let reverb: Float?
    let shelf: Float?
    let reference: String?
    let offset: Double?
}

private let rate = 44100
private let chunk: AVAudioFrameCount = 1024

// Write interleaved floats to scratch first. EXS output can exceed full scale.
// Use a second pass for constant gain, without hard clipping or flattening dynamics.
private final class Take {
    private let file: FileHandle
    private var peak: Float = 0
    private var power = 0.0
    private var samples = 0
    private var block = [Float]()
    private var activeWindows = Set<Int>()
    private let sampleRate: Int

    init(_ url: URL, rate: Int) throws {
        try Data().write(to:url,options:.withoutOverwriting)
        file=try FileHandle(forUpdating:url)
        sampleRate=rate
    }

    func append(_ buffer: AVAudioPCMBuffer) throws {
        guard let data=buffer.floatChannelData, buffer.frameLength>0,
              !buffer.format.isInterleaved,(1...2).contains(buffer.format.channelCount) else {throw Problem.invalidAudio}
        block.removeAll(keepingCapacity:true)
        let right=Int(buffer.format.channelCount)-1
        for i in 0..<Int(buffer.frameLength) {
            let a=data[0][i], b=data[right][i]
            guard a.isFinite,b.isFinite else {throw Problem.invalidAudio}
            let amplitude=max(abs(a),abs(b))
            peak=max(peak,amplitude)
            power+=Double(a)*Double(a)+Double(b)*Double(b)
            if amplitude>0.0001 {activeWindows.insert(samples*5/sampleRate)}
            samples+=2
            block.append(a)
            block.append(b)
        }
        try block.withUnsafeBytes {try file.write(contentsOf:$0)}
    }

    func finish(_ destination:URL) throws -> [String:Any] {
        defer {try? file.close()}
        guard samples>0,peak>0.0001,power>0 else {throw Problem.silence}
        let rms=sqrt(power/Double(samples))
        let gain=min(0.86/Double(peak),0.10/rms)
        try file.seek(toOffset:0)
        try Data().write(to:destination,options:.withoutOverwriting)
        let writer=try FileHandle(forWritingTo:destination)
        defer {try? writer.close()}
        var raw=[Int16]()
        var n=0
        while let data=try file.read(upToCount:65536),!data.isEmpty {
            guard data.count%4==0 else {throw Problem.invalidAudio}
            raw.removeAll(keepingCapacity:true)
            data.withUnsafeBytes { bytes in
                for i in stride(from:0,to:bytes.count,by:4) {
                    let x=bytes.loadUnaligned(fromByteOffset:i,as:Float.self)
                    raw.append(Int16((Double(x)*gain*32767).rounded()).littleEndian)
                }
            }
            n+=raw.count
            try raw.withUnsafeBytes {try writer.write(contentsOf:$0)}
        }
        guard n==samples else {throw Problem.incompleteRender}
        return ["rate":sampleRate,"frames":n/2,"raw_peak":peak,"gain_db":20*log10(gain),
                "output_peak":Double(peak)*gain,"active_windows":activeWindows.count]
    }
}

private func render(_ job:Job, _ take:Take) throws {
    guard let path=job.patch,let events=job.events,events.count<=200000,
          let wet=job.reverb,(0...100).contains(wet),
          let shelf=job.shelf,(-12...12).contains(shelf) else {throw Problem.invalidJob}
    let engine=AVAudioEngine(), sampler=AVAudioUnitSampler()
    let format=AVAudioFormat(standardFormatWithSampleRate:Double(rate),channels:2)!
    engine.attach(sampler)
    var last:AVAudioNode=sampler
    if shelf != 0 {
        let eq=AVAudioUnitEQ(numberOfBands:1)
        let band=eq.bands[0]
        band.filterType = .highShelf
        band.frequency=3200
        band.gain=shelf
        band.bypass=false
        engine.attach(eq)
        engine.connect(last,to:eq,format:format)
        last=eq
    }
    if wet>0 {
        let hall=AVAudioUnitReverb()
        hall.loadFactoryPreset(.mediumHall)
        hall.wetDryMix=wet
        engine.attach(hall)
        engine.connect(last,to:hall,format:format)
        last=hall
    }
    engine.connect(last,to:engine.mainMixerNode,format:format)
    let url=URL(fileURLWithPath:path)
    if let program=job.program {
        guard (0...127).contains(program) else {throw Problem.invalidJob}
        try sampler.loadSoundBankInstrument(at:url,program:UInt8(program),bankMSB:job.drums==true ? 120:121,bankLSB:0)
    } else {
        try sampler.loadInstrument(at:url)
    }
    try engine.enableManualRenderingMode(.offline,format:format,maximumFrameCount:chunk)
    try engine.start()
    defer {engine.stop()}
    guard let buffer=AVAudioPCMBuffer(pcmFormat:format,frameCapacity:chunk) else {throw Problem.invalidAudio}
    var head=0
    func advance(to end:Int) throws {
        guard head<=end,end<=job.frames else {throw Problem.invalidJob}
        while head<end {
            let count=AVAudioFrameCount(min(end-head,Int(chunk)))
            guard try engine.renderOffline(count,to:buffer) == .success,buffer.frameLength==count else {
                throw Problem.incompleteRender
            }
            try take.append(buffer)
            head+=Int(count)
        }
    }
    for event in events {
        guard event.count==3,(0...127).contains(event[1]),(0...127).contains(event[2]) else {throw Problem.invalidJob}
        try advance(to:event[0])
        let key=UInt8(event[1])
        if event[2]==0 {sampler.stopNote(key,onChannel:0)}
        else {sampler.startNote(key,withVelocity:UInt8(event[2]),onChannel:0)}
    }
    try advance(to:job.frames)
}

private func work(_ args:[String]) throws -> [String:Any] {
    guard args.count==4 else {throw Problem.invalidJob}
    let job=try JSONDecoder().decode(Job.self,from:Data(contentsOf:URL(fileURLWithPath:args[1])))
    guard (1...rate*600).contains(job.frames) else {throw Problem.invalidJob}
    let scratch=URL(fileURLWithPath:args[2]), pcm=URL(fileURLWithPath:args[3])
    if let path=job.reference {
        let audio=try AVAudioFile(forReading:URL(fileURLWithPath:path),commonFormat:.pcmFormatFloat32,interleaved:false)
        let format=audio.processingFormat
        guard let sr=Int(exactly:format.sampleRate),(16000...192000).contains(sr),
              (1...2).contains(format.channelCount),let offset=job.offset,(0...86400).contains(offset),
              job.frames<=rate*100,let buffer=AVAudioPCMBuffer(pcmFormat:format,frameCapacity:chunk) else {throw Problem.invalidAudio}
        let start=Int64((offset*Double(sr)).rounded())
        var remaining=Int((Double(job.frames)*Double(sr)/Double(rate)).rounded())
        guard start+Int64(remaining)<=audio.length else {throw Problem.incompleteRender}
        audio.framePosition=start
        let take=try Take(scratch,rate:sr)
        while remaining>0 {
            let count=AVAudioFrameCount(min(remaining,Int(chunk)))
            try audio.read(into:buffer,frameCount:count)
            guard buffer.frameLength==count else {throw Problem.incompleteRender}
            try take.append(buffer)
            remaining-=Int(count)
        }
        return try take.finish(pcm)
    }
    let take=try Take(scratch,rate:rate)
    try render(job,take)
    return try take.finish(pcm)
}

do {
    let stats=try work(CommandLine.arguments)
    FileHandle.standardOutput.write(try JSONSerialization.data(withJSONObject:stats,options:.sortedKeys))
} catch {
    FileHandle.standardError.write(Data("Sampler error: \(error)\n".utf8))
    exit(1)
}
