import AppKit
import ApplicationServices
import Foundation

struct PluginPoint: Codable {
    let tick:Int
    let value:Double?
}

func controlTolerance(_ key:String,_ target:Double) -> Double {
    if key.contains("Freq") {return max(1,abs(target)*0.036)}
    return 0.051
}

func oneControl(_ list:[Object], _ key:String) throws -> Object {
    let matches=list.filter{$0["key"] as? String==key}
    guard matches.count==1 else {throw BridgeError("Expected one control named "+key)}
    return matches[0]
}

func sendPress(_ button:AX) {
    DispatchQueue.global().async { _=AXUIElementPerformAction(button,"AXPress" as CFString) }
}

// Accessibility child order can run from the bottom of the strip upwards.
func signalOrder(_ strip:AX) -> [AX] {
    var rows=[(CGFloat,AX)]()
    for fx in elements(strip) where role(fx)=="AXGroup" && elements(fx).contains(where:{desc($0)=="open"}) {
        var pt=CGPoint.zero
        guard let pos=attr(fx,"AXPosition"),CFGetTypeID(pos)==AXValueGetTypeID(),
              AXValueGetValue(pos as! AXValue,.cgPoint,&pt),!rows.contains(where:{$0.0==pt.y}) else {return []}
        rows.append((pt.y,fx))
    }
    return rows.sorted{$0.0<$1.0}.map{$0.1}
}

func namedInsert(_ strip:AX,_ name:String,_ index:Int?) throws -> AX {
    if let i=index {
        let ordered=signalOrder(strip)
        guard i>=1,i<=ordered.count,desc(ordered[i-1])==name else {throw BridgeError("Check insert_index and processing_order in logic_inspector.")}
        return ordered[i-1]
    }
    return try one(elements(strip).filter{role($0)=="AXGroup" && desc($0)==name && elements($0).contains(where:{desc($0)=="open"})},"unique "+name)
}

extension Session {
    func mixStrip(_ r:Request) throws -> AX {
        let sidebar=try one(elements(win).filter{desc($0)=="Inspector"},"Inspector")
        let mixer=try one(groups(in:sidebar,named:"mixer",depth:5),"Inspector mixer")
        let strips=elements(mixer).filter{role($0)=="AXLayoutItem"}
        let index=r.target=="output" ? 1:0
        guard strips.indices.contains(index),desc(strips[index])==r.inspector_name,
              index==0 || r.inspector_name=="Stereo Out" else {throw BridgeError("Recheck the exact selected or Stereo Out strip in logic_inspector.")}
        return strips[index]
    }

    func choosePopup(_ button:AX, _ path:[String], _ check:() throws -> Void) throws {
        guard menuFrames().isEmpty else {throw BridgeError("An existing menu is open.")}
        try check()
        sendPress(button)
        var popup:AX?
        for _ in 0..<32 {
            usleep(40000)
            if let frame=menuFrames().values.first,let found=currentMenu(root,frame) {popup=found;break}
            if let found=elements(button).first(where:{role($0)=="AXMenu"}) {popup=found;break}
        }
        guard let menu=popup else {throw BridgeError("No accessible Logic popup. Check the screen.")}
        var picked=false
        defer {if !picked {try? action(menu,"AXCancel")}}
        var current=menu
        for (i,word) in path.enumerated() {
            let item=try one(elements(current,"AXChildren",512).filter{role($0)=="AXMenuItem" && stringAttr($0,"AXTitle")==word && canPress($0)},"enabled "+word)
            if i==path.count-1 {
                try check()
                try action(item)
                picked=true
            } else {
                current=try one(elements(item).filter{role($0)=="AXMenu"},"parameter submenu")
                try action(item)
            }
            usleep(250000)
        }
    }

    func mixOperation(_ r:Request) throws -> Object {
        try checkedStrip(r)
        let strip=try mixStrip(r)
        let slider=try one(elements(strip).filter{desc($0)=="volume fader"},"volume")
        guard let volume=rawNumber(slider)?.intValue,let rows=try inspector()["inspector_strips"] as? [Object],
              let inserts=rows.dropFirst(r.target=="output" ? 1:0).first?["inserts"] as? [Object] else {throw BridgeError("Missing strip details.")}
        let plug=r.plugin ?? ""
        let item=plug.isEmpty ? nil : try namedInsert(strip,plug,r.insert_index)
        let location=try? LogicPosition(self).tick()
        let curve=try JSONSerialization.jsonObject(with:JSONEncoder().encode(r.curve ?? []))
        let inputs:[Any]=[r.action,r.insert_index ?? 0,signalOrder(strip).map(desc),r.name ?? "",r.number ?? -1,r.inspector_name ?? "",r.target ?? "",plug,r.kind ?? "",r.control ?? "",r.value ?? -1,r.enabled ?? false,r.menu ?? [],curve,location ?? -1,volume,inserts]
        let stamp=try fingerprint(projectIdentity()+inputs)
        var reply:Object=["token":stamp,"result":"preview","applied":false,"verified":false,"channel":desc(strip),"before":inserts,"volume_raw":volume,"volume":stringAttr(slider,"AXValueDescription"),"tick":location ?? -1]
        guard r.apply==true else {return reply}
        guard stamp==r.token,menuFrames().isEmpty else {throw BridgeError("Stale strip preview or popup open.")}
        // These AX operations never move or click the pointer. Key, click
        // and scroll activity still interrupts a foreground operation.
        let input=try InputGuard(pointer:false)
        let old=try focusForMenu(r)
        defer {restoreFocus(old)}
        func check() throws {
            try input.check()
            try nativeFocus(r)
            guard try CFEqual(mixStrip(r),strip) else {throw BridgeError("Inspector changed.")}
        }
        try check()
        switch r.action {
        case "plugin_controls":
            guard let settings=try JSONSerialization.jsonObject(with:Data((r.control ?? "{}").utf8)) as? Object else {throw BridgeError("Invalid settings.")}
            reply.merge(try editControls(r,settings)){_,b in b}
        case "plugin_automation":return try pluginCurve(r,input,reply)
        default:
            if let dest=r.value,r.kind=="volume_raw" {
                guard (0...233).contains(dest),rawNumber(slider,"AXMinValue")?.intValue==0,rawNumber(slider,"AXMaxValue")?.intValue==233 else {throw BridgeError("Unexpected fader range.")}
                for i in 0..<234 {
                    if i%10==0 {try check()}
                    guard let prior=rawNumber(slider)?.intValue else {throw BridgeError("Missing fader.")}
                    if prior==dest {break}
                    guard AXUIElementSetAttributeValue(slider,"AXValue" as CFString,NSNumber(value:dest)) == .success,
                          let actual=rawNumber(slider)?.intValue,abs(dest-actual)<abs(dest-prior) else {throw BridgeError("Fader stopped moving. Check current value.")}
                }
                guard rawNumber(slider)?.intValue==dest else {throw BridgeError("Volume mismatch.")}
            } else if let fx=item,r.kind=="remove" {
                let button=try one(elements(fx).filter{desc($0)=="list"},"insert menu")
                try choosePopup(button,["No Plug-in"],check)
                let before=inserts.compactMap{$0["name"] as? String}
                let after=try inspector()["inspector_strips"] as? [Object]
                let list=after?.dropFirst(r.target=="output" ? 1:0).first?["inserts"] as? [Object]
                guard list?.compactMap({$0["name"] as? String})==before.filter({$0 != plug}) else {throw BridgeError("Check removed insert.")}
            } else if let fx=item,let flag=r.enabled,r.kind=="bypass" {
                let button=try one(elements(fx).filter{desc($0)=="bypass"},"bypass")
                guard let current=state(button) else {throw BridgeError("Unknown bypass state.")}
                if current != flag {try action(button);usleep(120000)}
                guard state(button)==flag else {throw BridgeError("Bypass mismatch.")}
            } else {throw BridgeError("Invalid strip edit.")}
            try check()
            reply["after"]=try inspector()["inspector_strips"]
            reply["observed_volume_raw"]=rawNumber(slider)
        }
        reply["verified"]=true
        reply["applied"]=true
        reply["result"]="readback"
        return reply
    }

    func pluginCurve(_ r:Request,_ input:InputGuard,_ preview:Object) throws -> Object {
        guard let n=r.number,let path=r.menu,path.count==2,let key=path.last,
              let points=r.curve,(1...12).contains(points.count),r.target=="selected",
              let visible=state(try automationSwitch()) else {throw BridgeError("Use the selected track and one numeric parameter.")}
        let parameter=path.joined(separator:": ")
        let ruler=try LogicPosition(self), initial=try ruler.raw()
        let write=points[0].value != nil
        var prev = -1
        for pt in points {
            _=try ruler.target(pt.tick)
            guard pt.tick>prev,(pt.value != nil)==write else {throw BridgeError("Order ticks and supply all values or none.")}
            prev=pt.tick
        }
        let deadline=Date().addingTimeInterval(125)
        let before=visible ? nil:try regionStamp(n)
        if !visible {try action(automationSwitch());usleep(300000)}
        var reply=preview,sent=[Int](),samples=[Object](),expected=[Int]()
        var last=initial
        func confirm(_ position:Int64) throws {
            try input.check()
            try nativeFocus(r)
            guard try ruler.raw()==position else {throw BridgeError("Playhead moved independently.")}
            let lane=try laneHeader(n)
            guard lane["mode"] as? String=="Read",lane["region"] as? Bool==false else {throw BridgeError("Use Track automation in Read mode.")}
        }
        func read() throws -> Object {
            try confirm(last)
            guard try laneHeader(n)["parameter"] as? String==parameter else {throw BridgeError("Wrong automation parameter.")}
            let button=try one(elements(try header(n)).filter{label($0)=="Automation Value"},"automation value")
            guard let raw=rawNumber(button)?.intValue else {throw BridgeError("Missing automation value.")}
            return ["tick":try ruler.tick(),"raw":raw,"display":stringAttr(button,"AXValueDescription")]
        }
        func move(_ pos:Int64) throws {
            try confirm(last)
            if last != pos {try seek(pos,r,deadline,input)}
            last=pos
            try confirm(pos)
        }
        func restore() throws {
            try move(initial)
            if !visible && (try? state(automationSwitch()))==true {try action(automationSwitch());usleep(240000)}
        }
        do {
            try confirm(initial)
            if try laneHeader(n)["parameter"] as? String != parameter {
                let button=try one(elements(try header(n)).filter{label($0)=="Automation Parameter"},"automation parameter")
                try choosePopup(button,path){try confirm(initial)}
            }
            _=try read()
            if write {
                for pt in points {
                    try move(ruler.target(pt.tick))
                    _=try read()
                    let command=try menuCommand(["Mix","Create Track Automation","Create 1 Automation Point for Visible Parameter"])
                    guard canPress(command),let goal=pt.value else {throw BridgeError("Focus Tracks and check Create Track Automation.")}
                    let result=try editControls(r,[key:goal])
                    usleep(130000)
                    let control=try oneControl(result["controls"] as? [Object] ?? [],key)
                    let current=try read()
                    guard let step=(control["step"] as? NSNumber)?.intValue,current["raw"] as? Int==step else {throw BridgeError("Dial and lane use different steps. Check current parameter.")}
                    try action(command)
                    sent.append(pt.tick)
                    expected.append(step)
                    usleep(220000)
                }
                // Force the last point to be evaluated from a different position too.
                try move(ruler.target(points.last!.tick==0 ? 1:0))
            }
            for pt in points {
                try move(ruler.target(pt.tick))
                samples.append(try read())
            }
            try restore()
            if let stamp=before,try regionStamp(n) != stamp {throw BridgeError("Region inventory changed.")}
            reply["verified"] = !write || expected==samples.compactMap{$0["raw"] as? Int}
            reply["result"]="sampled"
        } catch {
            reply["result"]="interrupted"
            reply["error"]=String(describing:error)
            try? restore()
        }
        reply["applied"] = !sent.isEmpty
        reply["sent_ticks"]=sent
        reply["expected_steps"]=expected
        reply["parameter"]=parameter
        reply["observed"]=samples
        reply["restored"]=(try? ruler.raw())==initial && (try? state(automationSwitch()))==visible
        return reply
    }
}
