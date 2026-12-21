import AppKit
import AudioToolbox
import ApplicationServices

private func code(_ n: UInt32) -> String {
    let bytes = [24,16,8,0].map { UInt8(truncatingIfNeeded: n >> $0) }
    return String(bytes: bytes, encoding: .macOSRoman) ?? String(n)
}

// Query registry metadata only. Never create an AU instance or run validation.
func installation() -> Object {
    var result = status()
    let url = logicProcess()?.bundleURL ??
        NSWorkspace.shared.urlForApplication(withBundleIdentifier: logicBundleID)
    if let url = url, let info = Bundle(url: url)?.infoDictionary {
        result["logic_version"] = info["CFBundleShortVersionString"]
        result["logic_build"] = info["CFBundleVersion"]
        let folder = url.appendingPathComponent("Contents/PlugIns/MIDI Device Plug-ins")
        let files = (try? FileManager.default.contentsOfDirectory(atPath: folder.path)) ?? []
        result["surface_modules"] = files.filter { $0.hasSuffix(".bundle") }
            .map { String($0.dropLast(7)) }.sorted()
    }
    var cursor: AudioComponent?
    var match = AudioComponentDescription()
    var units = [Object]()
    var count = 0
    while let component = AudioComponentFindNext(cursor, &match) {
        cursor = component
        count += 1
        if count > 32768 { result["truncated"] = true; break }
        var detail = AudioComponentDescription()
        guard AudioComponentGetDescription(component, &detail) == noErr else { continue }
        let kind = code(detail.componentType)
        guard ["aumu","aufx","aumf","aumi","augn","aumx","aupn","auol","auou","aufc"].contains(kind)
        else { continue }
        var title: Unmanaged<CFString>?
        var version: UInt32 = 0
        let vendor = code(detail.componentManufacturer)
        let subtype = code(detail.componentSubType)
        let key = [kind,subtype,vendor].joined(separator: "/")
        let ok = AudioComponentCopyName(component, &title) == noErr
        let full = ok ? (title?.takeRetainedValue() as String? ?? key) : key
        let pair = full.components(separatedBy: ": ")
        var row: Object = ["id":key, "type":kind, "vendor":pair.count>1 ? pair[0] : vendor,
                          "name":pair.count>1 ? pair.dropFirst().joined(separator: ": ") : full]
        if AudioComponentGetVersion(component, &version) == noErr {
            row["version"] = "\(version >> 16).\((version >> 8) & 255).\(version & 255)"
        }
        units.append(row)
    }
    result["units"] = units
    return result
}

func selectionMethod(_ group: AX, _ header: AX?) -> String {
    func writable(_ node: AX, _ attr: String) -> Bool {
        var flag: DarwinBoolean=false
        return AXUIElementIsAttributeSettable(node,attr as CFString,&flag) == .success && flag.boolValue
    }
    if writable(group,"AXSelectedChildren") {return "AXSelectedChildren"}
    if let h=header, writable(h,"AXSelected") {return "AXSelected"}
    return "manual"
}

extension Session {
    // Change only track selection. Never fall back to clicks or key events.
    func inventorySelect(_ r: Request) throws -> Object {
        guard let expected=r.window, let n=r.number, let name=r.name,
              let previous=r.offset, previous>0 else { throw BridgeError("Missing track identity.") }
        let group = try one(groups(in:panel,named:"tracks header"),"tracks header")
        func selected() -> [Int] {elements(group,"AXSelectedChildren",100).compactMap(trackNumber)}
        func check() throws {
            try validateProject(expected)
            guard let play=transport("play"), state(play)==false, selected()==[previous],
                  try trackInfo(header(n))["name"] as? String==name,
                  !elements(root,"AXWindows",48).contains(where:{stringAttr($0,"AXSubrole")=="AXDialog"})
            else {throw BridgeError("Selection changed, transport active or dialog open. Inspect the session.")}
        }
        try check()
        let target=try header(n)
        let method=selectionMethod(group,target)
        if previous == n {return ["selected":n,"applied":false]}
        guard r.apply==true else {return ["selected":previous,"would_select":n,"applied":false]}
        try check()
        let rc: AXError
        switch method {
        case "AXSelectedChildren":
            rc=AXUIElementSetAttributeValue(group,"AXSelectedChildren" as CFString,[target] as CFArray)
        case "AXSelected":
            rc=AXUIElementSetAttributeValue(target,"AXSelected" as CFString,kCFBooleanTrue)
        default:
            throw BridgeError("Selection is read-only. Select the track manually and refresh.")
        }
        guard rc == .success else {throw BridgeError("Logic does not expose selection in this layout.")}
        usleep(150000)
        try validateProject(expected)
        guard selected()==[n] else {throw BridgeError("Selection was not confirmed. Inspect the track headers.")}
        return ["selected":n,"applied":true]
    }
}

// Explicit one-component opt-in. The command-line helper exits after one request.
// A fresh AU may run vendor code or display a licensing dialog.
func probeUnit(_ r: Request) throws -> Object {
    guard r.apply == true, let id=r.plugin, let expected=r.name else {
        throw BridgeError("A confirmed registered unit is required.")
    }
    var cursor: AudioComponent?
    var match = AudioComponentDescription()
    var candidates = [AudioComponent]()
    while let component=AudioComponentFindNext(cursor,&match) {
        cursor=component
        var d=AudioComponentDescription()
        guard AudioComponentGetDescription(component,&d)==noErr else {continue}
        let kind=code(d.componentType)
        guard ["aumu","aufx","aumf","aumi","augn"].contains(kind),
              [kind,code(d.componentSubType),code(d.componentManufacturer)].joined(separator:"/")==id
        else {continue}
        var name: Unmanaged<CFString>?
        guard AudioComponentCopyName(component,&name)==noErr,
              let title=name?.takeRetainedValue() as String?,
              (title==expected || title.hasSuffix(": "+expected)) else {continue}
        candidates.append(component)
    }
    guard candidates.count==1 else {throw BridgeError("Expected one exact instrument, generator or effect.")}
    var temp: AudioComponentInstance?
    let rc=AudioComponentInstanceNew(candidates[0],&temp)
    guard rc==noErr, let unit=temp else {throw BridgeError("Unable to create a test instance (\(rc)).")}
    defer {AudioComponentInstanceDispose(unit)}
    var size: UInt32=0
    var writable: DarwinBoolean=false
    let list=kAudioUnitProperty_ParameterList, scope=kAudioUnitScope_Global
    guard AudioUnitGetPropertyInfo(unit,list,scope,0,&size,&writable)==noErr,
          size<=65536, size%4==0 else {throw BridgeError("Missing or oversized global parameter list.")}
    var ids=[AudioUnitParameterID](repeating:0,count:Int(size/4))
    if size>0 {
        let read=ids.withUnsafeMutableBytes { AudioUnitGetProperty(unit,list,scope,0,$0.baseAddress!,&size) }
        guard read==noErr else {throw BridgeError("Cannot read this Audio Unit's parameter list.")}
    }
    var rows=[Object]()
    for key in ids.prefix(Int(size/4)) {
        var info=AudioUnitParameterInfo()
        var bytes=UInt32(MemoryLayout.size(ofValue:info))
        guard AudioUnitGetProperty(unit,kAudioUnitProperty_ParameterInfo,scope,key,&info,&bytes)==noErr else {continue}
        let flags=info.flags.rawValue
        var label=withUnsafeBytes(of:info.name){String(decoding:$0.prefix(while:{$0 != 0}),as:UTF8.self)}
        if flags & (1<<27) != 0, let text=info.cfNameString {
            label=(flags & (1<<4) != 0 ? text.takeRetainedValue() : text.takeUnretainedValue()) as String
        }
        guard info.minValue.isFinite,info.maxValue.isFinite,info.defaultValue.isFinite else {continue}
        rows.append(["id":key,"label":label,"min":info.minValue,"max":info.maxValue,
                     "default":info.defaultValue,"unit_code":info.unit.rawValue,
                     "readable":flags & (1<<30) != 0,"writable":flags & (1<<31) != 0])
    }
    return ["id":id,"name":expected,"controls":rows,"reported":Int(size/4),
            "source":"Fresh Audio Unit, global parameter declarations only"]
}

extension Session {
    // Preflight refuses every existing dialogue. A paired postflight can dismiss
    // only one recognizable editor belonging to the still-selected strip.
    func padEditor(_ r: Request) throws -> Object {
        guard let expected=r.window, let n=r.number, let name=r.name else {
            throw BridgeError("Missing channel identity.")
        }
        try validateProject(expected)
        guard let play=transport("play"), state(play)==false else {throw BridgeError("Stop playback.")}
        let ins=try inspector()
        guard ins["selected_track_numbers"] as? [Int]==[n],
              let strips=ins["inspector_strips"] as? [Object],
              let strip=strips.first?["name"] as? String, strip==name, !strip.isEmpty else {
            throw BridgeError("Channel changed. Check the Inspector.")
        }
        func dialogs() -> [AX] {
            elements(root,"AXWindows",48).filter{stringAttr($0,"AXSubrole")=="AXDialog"}
        }
        if r.apply != true {
            guard dialogs().isEmpty else {throw BridgeError("An existing dialog is open. No navigation sent.")}
            return ["ready":true]
        }
        for _ in 0..<12 {
            let windows=dialogs()
            if windows.isEmpty {usleep(25000);continue}
            guard windows.count==1,let w=windows.first,stringAttr(w,"AXTitle")==strip else {
                throw BridgeError("Unrelated dialog. No editor closed.")
            }
            let toolbar=elements(w)
            guard ["bypass","compare","view"].allSatisfy({key in toolbar.contains(where:{desc($0)==key})}),
                  let close=toolbar.first(where:{role($0)=="AXButton" && desc($0)=="close"})
            else {usleep(25000);continue}
            try validateProject(expected)
            guard AXUIElementPerformAction(close,"AXPress" as CFString) == .success else {
                throw BridgeError("Editor close was not confirmed. Inspect Logic.")
            }
            usleep(65000)
            return ["appeared":true,"closed":dialogs().isEmpty]
        }
        guard dialogs().isEmpty else {throw BridgeError("Unrecognized editor. Inspect Logic.")}
        return ["appeared":false]
    }
}
