import AppKit
import ApplicationServices
import Foundation

// Do not take focus while someone is typing. Observe only event ages, never key contents.
struct InputGuard {
    let start=ProcessInfo.processInfo.systemUptime
    static func idle(_ seconds:Double, pointer:Bool=true) -> Bool {
        var events:[CGEventType]=[.keyDown,.leftMouseDown,.rightMouseDown,.otherMouseDown,.scrollWheel]
        if pointer {events.append(.mouseMoved)}
        return events.allSatisfy{CGEventSource.secondsSinceLastEventType(.combinedSessionState,eventType:$0)>=seconds}
    }
    private let pointer:Bool
    init(pointer:Bool=true) throws {
        self.pointer=pointer
        guard Self.idle(2,pointer:pointer),NSEvent.pressedMouseButtons==0,
              NSEvent.modifierFlags.intersection([.command,.option,.control,.shift]).isEmpty else {
            throw BridgeError("Keyboard or pointer busy. Keep input idle for two seconds before foreground work.")
        }
    }
    func check() throws {
        guard Self.idle(ProcessInfo.processInfo.systemUptime-start,pointer:pointer) else {
            throw BridgeError("Input detected. Check the project and any partial operation before continuing.")
        }
    }
}

struct LanePoint: Codable {
    let tick:Int
    let value:Int?
}

// Logic 10.6.2 exposes a 32.32 timeline with the project start at AXMinValue.
// Use the actual ruler reference. The LCD can hide divisions and ticks.
struct LogicPosition {
    let thumb:AX
    let origin:Int64
    let end:Int64
    static let unit:Int64=1<<32

    init(_ s:Session) throws {
        let ruler=try one(groups(in:s.panel,named:"tracks time ruler"),"Tracks time ruler")
        thumb=try one(elements(ruler).filter{desc($0)=="Playhead thumb"},"Playhead thumb")
        guard let lo=rawNumber(thumb,"AXMinValue")?.int64Value,
              let hi=rawNumber(thumb,"AXMaxValue")?.int64Value,lo>=0,hi>lo,
              lo % Self.unit==0,hi % Self.unit==0 else {throw BridgeError("Unrecognized Logic ruler.")}
        origin=lo
        end=hi
    }
    func raw() throws -> Int64 {
        guard let n=rawNumber(thumb)?.int64Value, n>=origin,n<=end else {
            throw BridgeError("Unreadable playhead. Stop Logic and refresh the session.")
        }
        return n
    }
    func tick() throws -> Int {Int((try raw()-origin)/Self.unit)}
    func target(_ tick:Int) throws -> Int64 {
        guard tick>=0,Int64(tick)<(end-origin)/Self.unit else {throw BridgeError("Point outside project.")}
        return origin+Int64(tick)*Self.unit
    }
    var display:String {stringAttr(thumb,"AXValueDescription").trimmingCharacters(in:.whitespaces)}
}

extension Session {
    func automationSwitch() throws -> AX {
        try one(studioChildren(panel,4).filter{label($0)=="Show/Hide Automation"},"Automation switch")
    }
    func nativeFocus(_ r:Request) throws {
        try checkedStrip(r)
        guard rawNumber(root,"AXFrontmost")?.boolValue==true,
              !elements(root,"AXWindows").contains(where:{label($0)=="Go To Position"}) else {
            throw BridgeError("Logic lost focus or a position dialog is open.")
        }
    }

    // AXValue on this version moves one segment even when given an absolute value.
    // Probe coarse-to-fine inside the modal dialog and commit only an exact match.
    func seek(_ dest:Int64,_ r:Request,_ deadline:Date,_ input:InputGuard) throws {
        try input.check()
        try nativeFocus(r)
        let ruler=try LogicPosition(self)
        if try ruler.raw()==dest {return}
        let cmd=try menuCommand(["Navigate","Go To","Position…"])
        guard canPress(cmd),Date()<deadline else {throw BridgeError("Cannot seek within the time budget.")}
        DispatchQueue.global().async {_=AXUIElementPerformAction(cmd,"AXPress" as CFString)}
        var dialog:AX?
        for _ in 0..<20 {
            usleep(30000)
            dialog=elements(root,"AXWindows").first{label($0)=="Go To Position"}
            if dialog != nil {break}
        }
        guard let go=dialog else {throw BridgeError("Missing position dialog. Inspect Logic.")}
        var pressed=false
        defer {if !pressed,let cancel=child(go,"AXCancelButton") {try? action(cancel)}}
        let rows=elements(go).filter{row in
            let seg=elements(row)
            return role(row)=="AXGroup" && seg.count==4 &&
                seg.enumerated().allSatisfy{ i,x in
                    role(x)=="AXSlider" && label(x)=="Segment "+String(i) &&
                    rawNumber(x,"AXEnabled")?.boolValue==true &&
                    rawNumber(x,"AXMinValue")?.int64Value==ruler.origin
                }
        }
        let sliders=elements(try one(rows,"musical position row"))
        let ok=try one(elements(go).filter{role($0)=="AXButton" && label($0)=="OK"},"position OK")
        var part=0
        for _ in 0..<2048 {
            try input.check()
            guard Date()<deadline,let v=rawNumber(sliders[0])?.int64Value,
                  v>=ruler.origin,v<=ruler.end,rawNumber(root,"AXFrontmost")?.boolValue==true else {
                throw BridgeError("Seek interrupted.")
            }
            if v==dest {break}
            // Estimate only the size of the next step. Validate against the live ruler.
            while part<3 && abs(dest-v)<[3840,960,240][part]*LogicPosition.unit {part+=1}
            guard AXUIElementSetAttributeValue(sliders[part],"AXValue" as CFString,NSNumber(value:dest)) == .success,
                  let next=rawNumber(sliders[0])?.int64Value,next>=ruler.origin,next<=ruler.end else {
                throw BridgeError("Position control unavailable.")
            }
            if abs(dest-next)>=abs(dest-v) || (next>dest) != (v>dest) && next != dest {
                guard part<3 else {throw BridgeError("No progress at tick resolution.")}
                part+=1
            }
        }
        guard rawNumber(sliders[0])?.int64Value==dest,canPress(ok),
              rawNumber(root,"AXFrontmost")?.boolValue==true else {throw BridgeError("Could not reach exact tick.")}
        try input.check()
        pressed=true
        try action(ok)
        for _ in 0..<24 {
            usleep(30000)
            if (try? LogicPosition(self).raw())==dest && !elements(root,"AXWindows").contains(where:{label($0)=="Go To Position"}) {
                usleep(95000)
                try nativeFocus(r)
                return
            }
        }
        throw BridgeError("Position mismatch. Inspect Logic.")
    }

    func laneFader(_ control:String) throws -> AX {
        let sidebar=try one(elements(win).filter{desc($0)=="Inspector"},"visible Inspector")
        let mixer=try one(groups(in:sidebar,named:"mixer",depth:5),"Inspector mixer")
        guard let strip=elements(mixer).first(where:{role($0)=="AXLayoutItem"}) else {throw BridgeError("Missing mixer strip.")}
        let key=control=="volume_raw" ? "volume fader":"pan"
        return try one(elements(strip).filter{desc($0)==key && role($0)=="AXSlider"},key)
    }

    // Never walk the automation sublanes on legacy Logic. Inspect only the header.
    func laneHeader(_ n:Int) throws -> Object {
        let fields=elements(try header(n))
        let mode=try one(fields.filter{label($0)=="Automation Mode"},"automation mode")
        let parameter=try one(fields.filter{label($0)=="Automation Parameter"},"automation parameter")
        let region=try one(fields.filter{["Show Region Based Automation","Enable Automation"].contains(label($0))},"automation scope")
        guard let flag=state(region),label(region) != "Enable Automation" || flag else {throw BridgeError("Unknown automation scope.")}
        return ["mode":stringAttr(mode,"AXValue"),"parameter":stringAttr(parameter,"AXValue"),"region":label(region)=="Show Region Based Automation" && flag,"scope_control":label(region)]
    }

    // Check the region inventory only with automation hidden. Some versions
    // return unrelated tracks or crash when traversing expanded sublanes.
    func regionStamp(_ n:Int) throws -> String {
        guard state(try automationSwitch())==false else {throw BridgeError("Hide automation to inspect regions.")}
        let page=try regions(n,0,100)
        guard let total=page["total"] as? Int,let rows=page["regions"] as? [Object],total==rows.count else {
            throw BridgeError("Use a regular track with up to 100 regions for region checks.")
        }
        return try fingerprint(rows.map{$0.filter{$0.key != "selected"}})
    }

    func lanePlan(_ r:Request) throws -> Object {
        try checkedStrip(r)
        guard let n=r.number,let control=r.control,["volume_raw","pan_raw"].contains(control),
              let points=r.lane,(1...16).contains(points.count),
              let shown=state(try automationSwitch()) else {throw BridgeError("Invalid lane request.")}
        let fader=try laneFader(control)
        let ruler=try LogicPosition(self)
        guard let value=rawNumber(fader)?.intValue,let lo=rawNumber(fader,"AXMinValue")?.intValue,
              let hi=rawNumber(fader,"AXMaxValue")?.intValue,
              (control=="volume_raw" ? (lo==0 && hi==233):(lo == -64 && hi==63)) else {throw BridgeError("Unknown fader range.")}
        let shift=control=="pan_raw" ? 64:0
        let write=points[0].value != nil
        var last = -1
        for p in points {
            _=try ruler.target(p.tick)
            guard p.tick>last,(p.value != nil)==write,((lo+shift)...(hi+shift)).contains(p.value ?? value+shift) else {
                throw BridgeError("Use increasing ticks and either supply every value or omit all values.")
            }
            last=p.tick
        }
        let list=try JSONSerialization.jsonObject(with:JSONEncoder().encode(points))
        let header=shown ? try laneHeader(n):[:]
        let current=try ruler.tick()
        let subTick=try ruler.raw()%LogicPosition.unit
        let stamp=write && !shown ? try regionStamp(n):""
        let token=try fingerprint(projectIdentity()+[n,r.name ?? "",control,current,subTick,value,list,shown,header,stamp])
        return ["token":token,"automation_visible":shown,"lane":header,"points":list,"initial_tick":current,"subtick":Double(subTick)/Double(LogicPosition.unit),
                "initial_value":value+shift,"min":lo+shift,"max":hi+shift,"region_stamp":stamp,"ppq":960,"operation":write ? "write":"sample",
                "warning":"Moves the playhead. Writing inserts native points and can change existing curves. No automatic undo. Existing points are not enumerated.",
                "applied":false,"verified":false,"result":"preview"]
    }
}

extension Session {
    func automationLane(_ r:Request) throws -> Object {
        var reply=try lanePlan(r)
        if r.apply != true {return reply}
        guard let token=r.token,reply["token"] as? String==token,let points=r.lane,let n=r.number,
              let control=r.control,menuFrames().isEmpty else {throw BridgeError("Stale lane plan. Refresh the preview.")}
        let input=try InputGuard(pointer:false)
        let old=try focusForMenu(r)
        defer {restoreFocus(old)}
        guard try lanePlan(r)["token"] as? String==token else {throw BridgeError("Strip or playhead changed.")}
        let deadline=Date().addingTimeInterval(41)
        let ruler=try LogicPosition(self)
        let initial=try ruler.raw()
        let write=points[0].value != nil
        let shift=control=="pan_raw" ? 64:0
        var faderTouched=false
        var opened=false
        var sent=[Int]()
        var observed=[Object]()
        var lastPosition=initial
        var plainVolume=false
        func confirm(_ position:Int64) throws {
            try input.check()
            try nativeFocus(r)
            guard try LogicPosition(self).raw()==position else {throw BridgeError("Playhead moved independently.")}
            if write {
                let info=try laneHeader(n)
                reply["lane"]=info
                let allowed=control=="volume_raw" ? ["Main: Volume"]:["Main: Pan","Main: Pan/Balance"]
                guard info["mode"] as? String=="Read",info["region"] as? Bool==false,
                      allowed.contains(info["parameter"] as? String ?? "") ||
                      (plainVolume && info["parameter"] as? String=="Volume") else {
                    throw BridgeError("Show the requested Main parameter in Track automation, mode Read.")
                }
            }
        }
        func moveTo(_ t:Int64) throws {
            try confirm(lastPosition)
            try seek(t,r,deadline,input)
            lastPosition=t
            try confirm(t)
        }
        do {
            try nativeFocus(r)
            try input.check()
            if write && reply["automation_visible"] as? Bool==false {
                try action(automationSwitch())
                usleep(220000)
                opened=true
            }
            // Legacy Logic abbreviates Main: Volume on a bare audio channel.
            // Do not open the automation popup on an already selected lane.
            if write && control=="volume_raw" {
                let lane=try laneHeader(n)
                if lane["parameter"] as? String=="Volume",lane["mode"] as? String=="Read",
                   lane["region"] as? Bool==false {
                    guard let strip=(try inspector()["inspector_strips"] as? [Object])?.first,
                          (strip["inserts"] as? [Object])?.isEmpty==true,
                          (strip["sends"] as? [Object])?.isEmpty==true,
                          (strip["processing_order"] as? [String])?.isEmpty==true,
                          ["Mono","Stereo"].contains(strip["format"] as? String ?? "") else {
                        throw BridgeError("Ambiguous Volume lane. Select Main: Volume on the target channel.")
                    }
                    plainVolume=true
                    reply["bare_volume_lane"]=true
                }
            }
            if write {
                for p in points {
                    let pos=try ruler.target(p.tick)
                    try moveTo(pos)
                    let cmd=try menuCommand(["Mix","Create Track Automation","Create 1 Automation Point for Visible Parameter"])
                    guard let desired=p.value,canPress(cmd) else {throw BridgeError("Focus Tracks and check Mix > Create Track Automation.")}
                    let goal=desired-shift
                    let fader=try laneFader(control)
                    for i in 0..<234 {
                        try input.check()
                        if i%10==0 {try confirm(pos)}
                        guard let prev=rawNumber(fader)?.intValue,Date()<deadline else {throw BridgeError("Fader unavailable or time exceeded.")}
                        if goal==prev {break}
                        faderTouched=true
                        guard AXUIElementSetAttributeValue(fader,"AXValue" as CFString,NSNumber(value:goal)) == .success,
                              let next=rawNumber(fader)?.intValue,abs(goal-next)<abs(goal-prev) else {
                            throw BridgeError("Fader did not advance toward target.")
                        }
                    }
                    try confirm(pos)
                    guard rawNumber(fader)?.intValue==goal,canPress(cmd) else {throw BridgeError("Check fader or command state.")}
                    sent.append(p.tick)
                    try action(cmd)
                    usleep(155000)
                }
                // A fresh seek is necessary even for a single point.
                if points.count==1 {
                    let other=points[0].tick==0 ? 1:0
                    try moveTo(ruler.target(other))
                }
            }
            for p in points {
                try moveTo(ruler.target(p.tick))
                let fader=try laneFader(control)
                guard let actual=rawNumber(fader)?.intValue else {throw BridgeError("Missing fader readback.")}
                observed.append(["tick":p.tick,"value":actual+shift,"display":stringAttr(fader,"AXValueDescription"),
                                 "position":try LogicPosition(self).display])
            }
            let matches=zip(points,observed).allSatisfy{p,x in p.value==nil || p.value==x["value"] as? Int}
            reply["verified"]=matches
            reply["result"]=matches ? (write ? "curve_read_back":"sampled"):"readback_mismatch"
        } catch {
            reply["result"]="interrupted"
            reply["detail"]=String(describing:error)
        }
        if (try? nativeFocus(r)) != nil,(try? LogicPosition(self).raw())==lastPosition {
            // Go To Position exposes whole ticks. A stopped playback cursor can sit between ticks.
            if initial != lastPosition {
                try? seek(initial-initial%LogicPosition.unit,r,Date().addingTimeInterval(5),input)
            }
        }
        // The visibility button is local to this Tracks view and works without reactivating Logic.
        if opened,(try? checkedStrip(r)) != nil,
           !elements(root,"AXWindows").contains(where:{label($0)=="Go To Position"}),
           let toggle=try? automationSwitch(),state(toggle)==true {
            try? action(toggle)
            usleep(150000)
        }
        let after=try? LogicPosition(self)
        reply["exact_playhead_restored"]=(try? after?.raw())==initial
        reply["playhead_restored"]=(try? after?.tick())==(reply["initial_tick"] as? Int)
        reply["view_restored"]=(try? state(automationSwitch()))==(reply["automation_visible"] as? Bool)
        if let before=reply["region_stamp"] as? String,!before.isEmpty {
            let observedStamp=(try? checkedStrip(r)) != nil ? try? regionStamp(n):nil
            reply["regions_checked"]=observedStamp != nil
            if let stamp=observedStamp {reply["regions_unchanged"]=stamp==before}
            if observedStamp != before {
                reply["verified"]=false
                reply["result"]=observedStamp==nil ? "check_view_and_regions":"inspect_regions"
            }
        }
        reply["points_sent"]=sent
        reply["applied"]=write ? (faderTouched || !sent.isEmpty) : !observed.isEmpty
        reply["observed"]=observed
        return reply
    }
}
