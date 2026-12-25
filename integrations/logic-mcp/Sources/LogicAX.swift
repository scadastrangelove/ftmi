import AppKit
import ApplicationServices
import Foundation

struct BridgeError: Error, CustomStringConvertible {
    let description: String
    init(_ text: String) {description = text}
}

func attr(_ el: AXUIElement, _ key: String) -> CFTypeRef? {
    var value: CFTypeRef?
    guard AXUIElementCopyAttributeValue(el, key as CFString, &value) == .success else {return nil}
    return value
}
func stringAttr(_ el: AXUIElement,_ key: String) -> String {
    if let str = attr(el,key) as? String {return String(str.prefix(180))}
    return ""
}
func elements(_ el: AXUIElement, _ key: String = "AXChildren", _ limit: Int = 160) -> [AXUIElement] {
    var refs: CFArray?
    guard AXUIElementCopyAttributeValues(el, key as CFString, 0, limit, &refs) == .success else { return [] }
    return refs as? [AXUIElement] ?? []
}
func child(_ el: AXUIElement, _ key:String) -> AXUIElement? {
    guard let value = attr(el,key), CFGetTypeID(value) == AXUIElementGetTypeID() else { return nil }
    return (value as! AXUIElement)
}
func logicRoot() throws -> AXUIElement {
    guard let logic = logicProcess() else { throw BridgeError("Logic Pro is not running.") }
    guard AXIsProcessTrusted() else { throw BridgeError("macOS Accessibility access is unavailable for this host.") }
    let root = AXUIElementCreateApplication(logic.processIdentifier)
    AXUIElementSetMessagingTimeout(root, 0.6)
    return root
}

typealias Object = [String:Any]
typealias AX = AXUIElement

func role(_ x: AX) -> String { stringAttr(x, "AXRole") }
func desc(_ x: AX) -> String { stringAttr(x, "AXDescription") }
func rawNumber(_ x: AX, _ name: String = "AXValue") -> NSNumber? { attr(x,name) as? NSNumber }
func displayValue(_ x: AX) -> Any? {
    let value=attr(x,"AXValue")
    if let number=value as? NSNumber {return number}
    return value as? String
}
func label(_ x: AX) -> String {
    let title = stringAttr(x, "AXTitle")
    return title.isEmpty ? desc(x) : title
}
func state(_ x: AX) -> Bool? {
    if let n = rawNumber(x) {
        switch n.doubleValue { case 0: return false; case 1: return true; default: return nil }
    }
    switch stringAttr(x, "AXValue").lowercased() {
    case "on","1": return true
    case "off","0": return false
    default: return nil
    }
}
func match(_ x: AX, _ key: String) -> Bool {
    desc(x).lowercased() == key || stringAttr(x,"AXTitle").lowercased() == key
}
func countChildren(_ x: AX) -> Int? {
    var count: CFIndex=0
    return AXUIElementGetAttributeValueCount(x,"AXChildren" as CFString,&count) == .success ? count : nil
}
func canPress(_ el: AX) -> Bool {
    var names: CFArray?
    return AXUIElementCopyActionNames(el,&names) == .success &&
        (names as? [String] ?? []).contains("AXPress") && rawNumber(el,"AXEnabled")?.boolValue == true
}
// Search structural groups only. Never traverse the region contents, plug-in editors or menu bar.
func groups(in root: AX, named target: String, depth: Int = 8, maxNodes: Int = 200) -> [AX] {
    var level = [root]
    var remaining = maxNodes
    var found = [AX]()
    for _ in 0...depth {
        var next = [AX]()
        for x in level {
            remaining -= 1
            if remaining < 0 {return found}
            if desc(x).lowercased() == target { found.append(x); continue }
            guard ["AXGroup","AXSplitGroup","AXScrollArea","AXList","AXWindow"].contains(role(x)) else {continue}
            if ["tracks contents","tracks header","library"].contains(desc(x).lowercased()) {continue}
            for el in elements(x, "AXChildren", 60) where ["AXGroup","AXSplitGroup","AXScrollArea","AXList","AXLayoutArea"].contains(role(el)) {
                next.append(el)
            }
        }
        if next.isEmpty {break}
        level=next
    }
    return found
}
func one(_ items: [AX], _ what: String) throws -> AX {
    guard items.count == 1, let first=items.first else {
        throw BridgeError("Expected one " + what + ", found " + String(items.count) + ". Check the Tracks window and the visible controls.")
    }
    return first
}
func trackNumber(_ el: AX) -> Int? {
    let text=desc(el)
    guard text.hasPrefix("Track ") else {return nil}
    return Int(text.dropFirst(6).prefix(while: { $0.isNumber }))
}
func stackButton(_ el: AX) -> Bool {
    role(el)=="AXButton" && stringAttr(el,"AXHelp").hasPrefix("Track Stack disclosure")
}

func screenLocked() -> Bool {
    let session=CGSessionCopyCurrentDictionary() as? [String:Any]
    return session?["CGSSessionScreenIsLocked"] as? Bool == true
}

struct Session {
    let root: AX
    let win: AX
    let title: String
    let panel: AX
    let bar: [AX]

    init() throws {
        let app=try logicRoot()
        guard let w=child(app,"AXMainWindow"), stringAttr(w,"AXSubrole") == "AXStandardWindow" else {
            if screenLocked() {
                throw BridgeError("The Mac is locked. After unlocking, recheck the project and any pending edit before retrying.")
            }
            throw BridgeError("Logic has no main project window. Open the Tracks window.")
        }
        let name=attr(w,"AXTitle") as? String ?? ""
        guard !name.isEmpty else {throw BridgeError("The Logic window is untitled.")}
        let kids=elements(w)
        let toolbar=try one(kids.filter{desc($0)=="Control Bar"}, "Logic control bar")
        root=app
        win=w
        title=name
        panel=try one(kids.filter{desc($0)=="Tracks"}, "Tracks group")
        bar=elements(toolbar)
    }

    func headers() throws -> [AX] {
        let h=try one(groups(in:panel,named:"tracks header"),"track header group")
        return elements(h,"AXChildren",2001).filter{role($0)=="AXLayoutItem" && trackNumber($0) != nil}
    }
    func header(_ n: Int) throws -> AX {
        try one(headers().filter{trackNumber($0)==n}, "track number " + String(n))
    }
    func transport(_ key: String) -> AX? {
        bar.first{ match($0,key) && ["AXCheckBox","AXButton"].contains(role($0)) }
    }
    func summary() throws -> Object {
        var result: Object=["window":title]
        if let location=attr(win,"AXDocument") as? String, let url=URL(string:location), url.isFileURL,
           url.pathExtension.lowercased()=="logicx" {
            result["project_path"]=url.path
        }
        let headers=try headers()
        result["track_count"]=headers.count
        result["fullscreen"]=rawNumber(win,"AXFullScreen")?.boolValue
        result["frontmost"]=logicProcess()?.isActive
        result["collapsed_stacks"]=headers.compactMap { h -> Int? in
            guard let button=elements(h).first(where: stackButton), state(button)==false else { return nil }
            return trackNumber(h)
        }
        for (key,control) in [("playing","play"), ("recording","record"), ("cycle","cycle"), ("metronome","click")] {
            if let el=transport(control) { result[key]=state(el) }
        }
        var position=Object()
        for grp in bar where role(grp)=="AXGroup" {
            let controls=elements(grp)
            for x in controls + controls.filter({role($0)=="AXGroup"}).flatMap({elements($0)}) {
                let key=desc(x).lowercased()
                if key=="display mode" {result["display"]=stringAttr(x,"AXValue")}
                if ["bar","beat","division","tick","hour","minute","second","frame","sub frame"].contains(key) {
                    position[key]=displayValue(x)
                }
                if key=="tempo" || key=="bpm" {
                    result["tempo_display"]=displayValue(x)
                }
            }
        }
        result["position"]=position
        if result["tempo_display"] == nil {result["tempo_note"]="Tempo is not exposed by the current LCD. No estimate made."}
        return result
    }
    func trackInfo(_ h: AX) -> Object {
        var row:Object=[:]
        row["number"]=trackNumber(h)
        let kids=elements(h)
        if let field=kids.first(where:{role($0)=="AXTextField"}) {row["name"]=desc(field)}
        for e in kids {
            let key=desc(e).lowercased()
            if stackButton(e) {row["expanded"]=state(e)}
            if role(e)=="AXCheckBox" && ["mute","solo","record enable","input monitoring"].contains(key) {
                let field=key.replacingOccurrences(of:" ",with:"_")
                if let flag=state(e) {row[field]=flag}
                else if rawNumber(e)?.intValue == 2 {row[field+"_state"]="mixed"}
            }
            if role(e)=="AXSlider" && key=="volume" {
                row["volume_raw"]=rawNumber(e)
                if !stringAttr(e,"AXValueDescription").isEmpty {row["volume_display"]=stringAttr(e,"AXValueDescription")}
            }
            if role(e)=="AXSlider" && stringAttr(e,"AXHelp").hasPrefix("Pan/Balance") {row["pan_raw"]=rawNumber(e)}
        }
        if row["name"]==nil {row["header"]=desc(h)}
        return row
    }
    func tracks(_ offset:Int, _ limit:Int) throws -> Object {
        let list=try headers()
        return ["window":title,"offset":offset,"total":list.count,
                "tracks":list.dropFirst(offset).prefix(limit).map{trackInfo($0)}]
    }
    func regions(_ number:Int, _ offset:Int, _ limit:Int) throws -> Object {
        try regionViewSafe()
        let h=try header(number)
        // A collapsed stack exposes a synthetic overview with placeholder bar numbers.
        let track=trackInfo(h)
        if track["expanded"] as? Bool == false {
            return ["window":title,"track":track,"total":NSNull(),"offset":offset,"regions":[Object](),
                    "note":"Collapsed Track Stack. Expand it and query the individual track numbers."]
        }
        let group=try one(groups(in:panel,named:"tracks contents"),"track contents")
        let lane=try one(elements(group,"AXChildren",2001).filter{trackNumber($0)==number},"region lane")
        guard desc(lane)==desc(h) else { throw BridgeError("Header and lane changed. Refresh track list.") }
        guard let total=countChildren(lane) else { throw BridgeError("Logic did not expose the region count.") }
        var refs:CFArray?
        if total>offset && AXUIElementCopyAttributeValues(lane, "AXChildren" as CFString, offset, min(limit,total-offset), &refs) != .success {
            throw BridgeError("Logic did not expose the regions.")
        }
        let rows=(refs as? [AX] ?? []).enumerated().map { i,r -> Object in
            var data:Object=["index":offset+i+1,"description":desc(r),"kind":stringAttr(r,"AXRoleDescription")]
            data["duration"]=stringAttr(r,"AXSizeDescription").trimmingCharacters(in:.whitespaces)
            let help=stringAttr(r,"AXHelp")
            if help.hasPrefix("Region starts") {
                let range=help.components(separatedBy:". ").first ?? help
                let parts=range.dropFirst("Region starts at ".count).components(separatedBy:" and ends at ")
                if parts.count==2 {
                    data["start"]=parts[0].trimmingCharacters(in:.whitespaces)
                    data["end"]=parts[1].trimmingCharacters(in:.whitespaces)
                } else {data["range"]=range}
                if help.contains("MIDI region.") { data["kind"]="MIDI" }
                if help.contains("Audio region.") { data["kind"]="Audio" }
            }
            data["selected"]=rawNumber(r,"AXSelected")?.boolValue
            return data
        }
        return ["window":title,"track":track,"total":total,"offset":offset,"regions":rows]
    }
    func inspector() throws -> Object {
        let sidebar=try one(elements(win).filter{desc($0)=="Inspector"},"visible inspector")
        let mixer=try one(groups(in:sidebar,named:"mixer",depth:5),"inspector mixer")
        let strips=elements(mixer).filter{role($0)=="AXLayoutItem"}.map { strip -> Object in
            var data:Object=["name":desc(strip)]
            var fx=[Object](), sends=[Object]()
            let controls=elements(strip)
            for (index,control) in controls.enumerated() {
                let name=desc(control)
                if ["mute","solo","record","monitoring","dim"].contains(name) {data[name]=state(control)}
                if role(control)=="AXButton" {
                    if name=="peak" || name=="gain reduction meter" {
                        let text=stringAttr(control,"AXValue").trimmingCharacters(in:.whitespaces)
                        if !text.isEmpty {data[name=="peak" ? "peak_display" : "reduction_display"]=text}
                    }
                    if name=="Stereo Output" || name=="No Output" || name.hasPrefix("Output ") {data["output"]=name}
                    // The same Bus label can be a child output or an aux input.
                    // Logic 10.6.2 exposes these next to different controls.
                    // Sends are AXGroups and must not be mistaken for either.
                    if name.hasPrefix("Bus "),let bus=Int(name.dropFirst(4)),bus>0,index>0 {
                        let previous=desc(controls[index-1])
                        if previous=="group" {data["output"]=name}
                        if previous=="channel mode" {data["input"]=name}
                    }
                    if name=="channel mode" {data["format"]=displayValue(control)}
                    if name.hasPrefix("library indicator, "), state(control)==true {
                        let key=String(name.dropFirst("library indicator, ".count))
                        if !key.isEmpty && key != "(null)" {data["library_target"]=key}
                    }
                }
                if ["volume fader","pan"].contains(name) {
                    let display=stringAttr(control,"AXValueDescription")
                    if !display.isEmpty {data[name=="pan" ? "pan" : "volume"]=display}
                }
                if role(control)=="AXGroup" {
                    let sub=elements(control)
                    guard let bypass=sub.first(where:{desc($0)=="bypass"}) else {continue}
                    var item:Object=["name":name]
                    item["bypassed"]=state(bypass)
                    if sub.contains(where:{desc($0)=="open"}) {fx.append(item)}
                    else if name.lowercased().hasPrefix("bus ") {sends.append(item)}
                }
            }
            data["processing_order"]=signalOrder(strip).map(desc)
            data["inserts"]=fx
            data["sends"]=sends
            return data
        }
        var result:Object=["window":title,"inspector_strips":strips]
        if let headers=groups(in:panel,named:"tracks header").first {
            let selected=elements(headers,"AXSelectedChildren",2001)
            result["selected_track_numbers"]=selected.compactMap(trackNumber)
            result["selection_method"]=selectionMethod(headers, selected.first)
        }
        // The Library label can be a patch, instrument or an insert setting. Do not
        // attribute it to a particular plug-in or confuse it with the renamed track.
        if let library=elements(win).first(where:{desc($0)=="Library"}),
           let group=elements(library).first(where:{desc($0)=="Library"}),
           let split=elements(group).first(where:{role($0)=="AXSplitGroup"}),
           let label=elements(split).first(where:{role($0)=="AXStaticText"}) {
            result["library_display"]=displayValue(label) ?? stringAttr(label,"AXTitle")
        }
        return result
    }
    func validateProject(_ expected:String) throws {
        guard !expected.isEmpty, title == expected,
              let current=child(root,"AXMainWindow"), CFEqual(current,win),
              (attr(current,"AXTitle") as? String)==expected,
              rawNumber(win,"AXModal")?.boolValue == false,
              elements(win, "AXSheets").isEmpty,
              !elements(win).contains(where:{role($0)=="AXSheet"}) else {
            throw BridgeError("Wrong project window or modal dialog. Refresh logic_session before proceeding.")
        }
        guard let record=transport("record"), state(record)==false else {
            throw BridgeError("Recording is active or unknown. No action was sent.")
        }
    }

    func fullscreen(_ request:Request) throws -> Object {
        guard let expected=request.window, let desired=request.enabled else { throw BridgeError("Missing window or state.") }
        try validateProject(expected)
        let key="AXFullScreen" as CFString
        guard let before=rawNumber(win,"AXFullScreen")?.boolValue else {throw BridgeError("No fullscreen state.")}
        var result:Object=["window":title,"before":before,"desired":desired,"would_change":before != desired,"applied":false]
        if desired==before {result["result"]="already_set"; return result}
        var writable=DarwinBoolean(false)
        guard AXUIElementIsAttributeSettable(win,key,&writable) == .success, writable.boolValue else {
            throw BridgeError("This window cannot change fullscreen mode.")
        }
        guard request.apply==true else {result["result"]="preview";return result}
        try validateProject(expected)
        guard rawNumber(win,"AXFullScreen")?.boolValue==before,
              AXUIElementSetAttributeValue(win,key,desired ? kCFBooleanTrue : kCFBooleanFalse) == .success else {
            throw BridgeError("Could not confirm fullscreen change. Read logic_session.")
        }
        for _ in 0..<20 {
            Thread.sleep(forTimeInterval:0.1)
            if let current=child(root,"AXMainWindow"), CFEqual(current,win), stringAttr(current,"AXTitle")==expected,
               rawNumber(current,"AXFullScreen")?.boolValue==desired {
                result["result"]="verified"; result["applied"]=true
                return result
            }
        }
        throw BridgeError("Space transition unconfirmed. Read logic_session.")
    }

    // Only named controls are supported. A request performs at most one press.
    func setSwitch(_ request:Request) throws -> Object {
        guard let expected=request.window, let key=request.control, let desired=request.enabled else { throw BridgeError("Missing window, control or state.") }
        guard ["play","cycle","mute","solo","expanded"].contains(key) else {throw BridgeError("Unsupported switch.")}
        try validateProject(expected)
        var response:Object=["window":title,"control":key,"desired":desired,"applied":false]
        let current:AX
        var checkHeader:AX?
        if ["mute","solo","expanded"].contains(key) {
            guard let num=request.number, let name=request.name, !name.isEmpty, name.count < 180 else { throw BridgeError("Exact track number and name required.") }
            let h=try header(num)
            let row=trackInfo(h)
            guard (row["name"] as? String)==name else {throw BridgeError("Track name mismatch. Refresh logic_tracks.")}
            checkHeader=h
            if key=="expanded" {
                current=try one(elements(h).filter(stackButton), "Track Stack disclosure")
            } else {
                current=try one(elements(h).filter{role($0)=="AXCheckBox" && desc($0).lowercased()==key}, "track switch")
            }
            response["name"]=name
            response["number"]=num
        } else {
            guard request.number==nil && request.name==nil else {throw BridgeError("Transport cannot specify a track.")}
            current=try one(bar.filter{role($0)=="AXCheckBox" && match($0,key)},"transport switch")
        }
        guard let before=state(current) else {throw BridgeError("Unknown or mixed switch state.")}
        response["before"]=before
        response["would_change"]=before != desired
        if before == desired {response["result"]="already_set"; return response}
        let target:AX
        if key=="play" && !desired {
            target=try one(bar.filter{role($0)=="AXButton" && match($0,"stop")},"Stop button")
        } else {target=current}
        guard canPress(target) else {throw BridgeError("Requested action is unavailable.")}
        guard request.apply == true else {response["result"]="preview";return response}
        try validateProject(expected)
        if let h=checkHeader, let n=request.number {
            let fresh=try header(n)
            guard CFEqual(fresh,h), (trackInfo(fresh)["name"] as? String) == request.name else {throw BridgeError("Track changed before action.")}
        }
        guard state(current)==before else {throw BridgeError("Switch changed before action.")}
        guard AXUIElementPerformAction(target,"AXPress" as CFString) == .success else {
            throw BridgeError("Could not confirm the action. Read the current state before any retry.")
        }
        for _ in 0..<12 {
            Thread.sleep(forTimeInterval:0.04)
            if let active=child(root,"AXMainWindow"), CFEqual(active,win), (attr(active,"AXTitle") as? String)==title, state(current)==desired {
                response["result"]="verified"
                response["applied"]=true
                response["after"]=desired
                return response
            }
        }
        throw BridgeError("One press sent but change not verified. Do not repeat automatically.")
    }
}
