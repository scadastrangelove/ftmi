import AppKit
import ApplicationServices
import CryptoKit
import Foundation

struct FaderPoint: Decodable {
    let seconds: Double
    let value: Int
}

func fingerprint(_ parts: [Any]) throws -> String {
    let data = try JSONSerialization.data(withJSONObject:parts,options:.sortedKeys)
    return SHA256.hash(data:data).map{String(format:"%02x",$0)}.joined()
}

func action(_ target: AX, _ name: String = "AXPress") throws {
    guard AXUIElementPerformAction(target,name as CFString) == .success else {
        throw BridgeError("Logic did not confirm the action. Inspect state before any retry.")
    }
}

func studioChildren(_ parent:AX,_ depth:Int)->[AX] {
    if depth<1 {return []}
    return elements(parent).flatMap{x -> [AX] in
        if ["AXGroup","AXSplitGroup","AXScrollArea","AXRadioGroup","AXUnknown"].contains(role(x)),
           !["Tracks contents","Tracks header"].contains(desc(x)) {return [x]+studioChildren(x,depth-1)}
        return [x]
    }
}

extension Session {
    func createFromSheet(_ kind:String) throws {
        let buttons=studioChildren(panel,5).filter{role($0)=="AXButton" && desc($0).hasPrefix("New Tracks")}
        let trigger=try one(buttons,"New Tracks button")
        guard canPress(trigger) else {throw BridgeError("New Tracks unavailable.")}
        try action(trigger)
        var newSheet:AX?
        for _ in 0..<18 {
            usleep(60000)
            newSheet=elements(win).first{role($0)=="AXSheet" && label($0)=="New Track"}
            if newSheet != nil {break}
        }
        guard let sheet=newSheet else {throw BridgeError("Check Logic for a New Track sheet.")}
        var sent=false
        defer {
            if !sent,let cancel=elements(sheet).first(where:{label($0)=="Cancel"}) {try? action(cancel)}
        }
        let choice=kind=="audio" ? "Audio":"Software Instrument"
        let button=try one(studioChildren(sheet,2).filter{role($0)=="AXRadioButton" && label($0)==choice},choice)
        if state(button)==false {try action(button);usleep(220000)}
        let options=studioChildren(sheet,4)
        let libraryVisible=elements(win).contains{desc($0)=="Library"}
        let audioFlags=options.filter{["Record Enable","Input Monitoring"].contains(label($0))}
        guard state(button)==true,
              kind != "audio" || (audioFlags.count==2 && audioFlags.allSatisfy{state($0)==false}),
              elements(sheet).filter({role($0)=="AXTextField"}).map({stringAttr($0,"AXValue")})==["1"],
              !options.contains(where:{label($0)=="Open Library" && !libraryVisible && state($0) != false}),
              let play=transport("play"),state(play)==false,let rec=transport("record"),state(rec)==false,
              let current=child(root,"AXMainWindow"),CFEqual(current,win)
        else {throw BridgeError("Choose one track, monitoring, recording and Open Library off. Check the New Track defaults.")}
        let create=try one(elements(sheet).filter{label($0)=="Create"},"Create")
        guard canPress(create) else {throw BridgeError("Create is unavailable.")}
        sent=true
        try action(create)
    }

    func focusForMenu(_ r:Request) throws -> NSRunningApplication? {
        guard r.allow_editor==true,let app=logicProcess() else {throw BridgeError("Allow Logic to come forward for menu operations.")}
        if rawNumber(root,"AXFrontmost")?.boolValue==true {return nil}
        let old=NSWorkspace.shared.frontmostApplication
        guard AXUIElementSetAttributeValue(root,"AXFrontmost" as CFString,kCFBooleanTrue) == .success || app.activate(options:[.activateIgnoringOtherApps]) else {throw BridgeError("Cannot activate Logic.")}
        for _ in 0..<18 {
            usleep(30000)
            if rawNumber(root,"AXFrontmost")?.boolValue==true {usleep(120000);return old}
        }
        throw BridgeError("Logic did not become active.")
    }

    func restoreFocus(_ old:NSRunningApplication?) {
        if let old=old,rawNumber(root,"AXFrontmost")?.boolValue==true { _ = AXUIElementSetAttributeValue(AXUIElementCreateApplication(old.processIdentifier),"AXFrontmost" as CFString,kCFBooleanTrue) }
    }

    func menuCommand(_ path:[String]) throws -> AX {
        guard var node=child(root,"AXMenuBar") else {throw BridgeError("Missing Logic menu bar.")}
        for (i,word) in path.enumerated() {
            if i>0 {node=try one(elements(node).filter{role($0)=="AXMenu"},"submenu")}
            node=try one(elements(node).filter{stringAttr($0,"AXTitle")==word},"menu item "+word)
        }
        guard role(node)=="AXMenuItem" else {throw BridgeError("Unavailable command. Check focus and dialogs.")}
        return node
    }

    func projectIdentity() -> [Any] {
        [title,logicProcess()?.processIdentifier ?? 0,attr(win,"AXDocument") as? String ?? ""]
    }

    func headerIDs() throws -> [[String]] {
        try headers().map{h in [String(trackNumber(h) ?? -1),trackInfo(h)["name"] as? String ?? ""]}
    }

    func createTrack(_ r:Request) throws -> Object {
        let options=["audio":["Track","New Audio Track"],
                     "instrument":["Track","New Software Instrument Track"],
                     "duplicate":["Track","Other","New Track With Duplicate Settings"]]
        guard let kind=r.kind,let path=options[kind],let n=r.number else {throw BridgeError("Unknown track type.")}
        try checkedStrip(r)
        if kind=="duplicate" && r.allow_editor != true {throw BridgeError("Duplicate settings needs foreground=true.")}
        if r.allow_editor==true {_=try menuCommand(path)}
        let before=try headerIDs()
        guard before.count<2000 else {throw BridgeError("Too many visible tracks.")}
        let token=try fingerprint(projectIdentity()+[before,kind,n,r.allow_editor==true])
        var reply:Object=["token":token,"requested":kind,"after_track":n,"visible_before":before.count,
                          "applied":false,"verified":false,"result":"preview",
                          "warning":"Adds and selects one track. Logic may auto-arm it and load its default patch."]
        if r.apply != true {return reply}
        guard token==r.token else {throw BridgeError("Track list changed. Preview again.")}
        try checkedStrip(r)
        let old = r.allow_editor == true ? try focusForMenu(r) : nil
        defer {restoreFocus(old)}
        try checkedStrip(r)
        if r.allow_editor==true {
            if !canPress(try menuCommand(path)) {
                guard let main=child(root,"AXMenuBar") else {throw BridgeError("No menu.")}
                let track=try one(elements(main).filter{label($0)=="Track"},"Track menu")
                try action(track)
                usleep(120000)
                if !canPress(try menuCommand(path)) {
                    try? action(track, "AXCancel")
                    throw BridgeError("Track menu unavailable.")
                }
            }
            try checkedStrip(r)
            let item=try menuCommand(path)
            try action(item)
        } else {
            try createFromSheet(kind)
        }
        reply["applied"]=true
        reply["result"]="check_tracks"
        for _ in 0..<18 {
            usleep(125000)
            guard let fresh=try? Session(), fresh.title==title,
                  (try? fresh.validateProject(title)) != nil else {continue}
            let after=try fresh.headerIDs()
            reply["visible_after"]=after.count
            if after.count==before.count {continue}
            guard after.count==before.count+1,
                  let selected=try fresh.inspector()["selected_track_numbers"] as? [Int],selected.count==1,
                  let i=after.firstIndex(where:{$0.first==String(selected[0])}) else {break}
            var remaining=after
            let row=remaining.remove(at:i)
            guard remaining.map({$0.last})==before.map({$0.last}),row[1] != "" else {break}
            reply["observed"]=try fresh.trackInfo(fresh.header(selected[0]))
            reply["frontmost_after"]=rawNumber(root,"AXFrontmost")?.boolValue
            reply["verified"]=true
            reply["result"]="one_new_selected_track"
            break
        }
        return reply
    }

    // Only named header sliders. Keep one AX reference and check for manual changes between points.
    func ride(_ r:Request) throws -> Object {
        guard let window=r.window,let n=r.number,let name=r.name,
              let key=r.control,["volume_raw","pan_raw"].contains(key),let old=r.value,
              let points=r.points,(1...128).contains(points.count) else {throw BridgeError("Incomplete fader plan.")}
        let h=try header(n)
        let slider=try one(elements(h).filter{role($0)=="AXSlider" &&
            (key=="volume_raw" ? match($0,"volume") : stringAttr($0,"AXHelp").hasPrefix("Pan/Balance"))},"track slider")
        var writable:DarwinBoolean=false
        guard let lo=rawNumber(slider,"AXMinValue")?.intValue,let hi=rawNumber(slider,"AXMaxValue")?.intValue,
              AXUIElementIsAttributeSettable(slider,"AXValue" as CFString,&writable) == .success,writable.boolValue else {
            throw BridgeError("This header does not expose a writable slider.")
        }
        var previous = -1.0
        for p in points {
            guard p.seconds>=0,p.seconds<=45,p.seconds-previous>=0.0499,(lo...hi).contains(p.value) else {
                throw BridgeError("Use increasing offsets 50 ms apart, up to 45 seconds. Slider range \(lo)...\(hi).")
            }
            previous=p.seconds
        }
        func check(_ expected:Int) throws {
            try validateProject(window)
            guard let play=transport("play"),state(play)==(r.enabled==true),
                  CFEqual(try header(n),h),trackInfo(h)["name"] as? String==name,
                  rawNumber(slider)?.intValue==expected else {throw BridgeError("Track, transport or fader changed. Read the mixer again.")}
        }
        try check(old)
        var reply:Object=["before":old,"min":lo,"max":hi,"applied":false,"verified":false,"observed":[Object]()]
        if r.apply != true {return reply}
        let start=ProcessInfo.processInfo.systemUptime
        var expected=old
        var observed=[Object]()
        for p in points {
            let wait=start+p.seconds-ProcessInfo.processInfo.systemUptime
            if wait>0 {Thread.sleep(forTimeInterval:wait)}
            do {
                try check(expected)
                let elapsed=ProcessInfo.processInfo.systemUptime-start
                guard elapsed-p.seconds<0.24 else {throw BridgeError("Fader schedule missed. Check playback and load.")}
                // Some Logic headers expose AXValue as a relative step. Advance only after
                // confirmed monotone progress, stop on a stale value or direction change.
                var cursor=expected
                while cursor != p.value {
                    if cursor != expected {try check(cursor)}
                    guard ProcessInfo.processInfo.systemUptime-start-p.seconds<3 else {
                        throw BridgeError("Fader slew timed out. Inspect the partial move.")
                    }
                    reply["applied"]=true
                    guard AXUIElementSetAttributeValue(slider,"AXValue" as CFString,NSNumber(value:p.value)) == .success
                        else {throw BridgeError("Fader write failed.")}
                    usleep(6500)
                    var next=rawNumber(slider)?.intValue
                    if next==cursor {usleep(18000);next=rawNumber(slider)?.intValue}
                    guard let observed=next, observed != cursor,
                          (min(cursor,p.value)...max(cursor,p.value)).contains(observed) else {
                        throw BridgeError("Fader stalled or moved unexpectedly. Read the actual value.")
                    }
                    cursor=observed
                }
                let actual=rawNumber(slider)?.intValue ?? -1
                observed.append(["seconds":elapsed,"requested":p.value,"value":actual,"display":stringAttr(slider,"AXValueDescription")])
                guard actual==p.value else {throw BridgeError("Fader readback mismatch.")}
                expected=actual
            } catch {reply["problem"]=String(describing:error);break}
        }
        reply["observed"]=observed
        if observed.count==points.count && reply["problem"]==nil {
            try check(expected)
            reply["verified"]=true
        }
        return reply
    }
}
