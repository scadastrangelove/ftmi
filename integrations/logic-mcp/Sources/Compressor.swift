import ApplicationServices
import Foundation

// Logic's Controls view has named rows and real engineering units. The sliders
// use discrete, sometimes nonlinear steps. Read the actual display after writes.
func pressControl(_ node: AX) throws {
    let status=AXUIElementPerformAction(node,"AXPress" as CFString)
    guard status == .success
    else { throw BridgeError("Logic refused \(status.rawValue): \(label(node)).") }
    usleep(30000)
}

func switchView(_ window: AX, _ target: String) throws {
    let view=try one(elements(window).filter{role($0)=="AXMenuButton" && desc($0)=="view"},"View")
    try pressControl(view)
    let menu=try one(elements(view).filter{role($0)=="AXMenu"},"View menu")
    do {
        let available=elements(menu).filter{role($0)=="AXMenuItem"}
        let chosen=(target=="Editor" && !available.contains(where:{label($0)=="Editor"})) ? "RemoteView" : target
        let item=try one(available.filter{label($0)==chosen},chosen)
        try pressControl(item)
        usleep(50000)
    } catch {
        AXUIElementPerformAction(menu,"AXCancel" as CFString)
        throw error
    }
}

func chainSource(_ toolbar:[AX]) -> String? {
    guard let i=toolbar.indices.first(where:{role(toolbar[$0])=="AXStaticText" &&
        (stringAttr(toolbar[$0],"AXValue")=="Side Chain:" || label(toolbar[$0])=="Side Chain:")}),
        i>0, role(toolbar[i-1])=="AXPopUpButton" else {return nil}
    return stringAttr(toolbar[i-1],"AXValue").trimmingCharacters(in:.whitespacesAndNewlines)
}

func parameterRows(_ toolbar:[AX]) -> [[AX]] {
    let tables=toolbar.filter{role($0)=="AXScrollArea"}.flatMap{elements($0)}.filter{role($0)=="AXTable"}
    guard tables.count==1 else {return []}
    return elements(tables[0],"AXChildren",300).filter{role($0)=="AXRow"}.compactMap{ row in
        guard let cell=elements(row).first,role(cell)=="AXCell" else{return nil}
        return elements(cell)
    }
}

func parameterName(_ node:AX) -> String {
    let name=stringAttr(node,"AXValue")
    return (name.isEmpty ? label(node) : name).trimmingCharacters(in:CharacterSet(charactersIn:": "))
}

struct Dial {
    let slider:AX, display:AX
    init(_ parts:[AX]) throws {
        guard parts.count==3,role(parts[1])=="AXGroup",role(parts[2])=="AXSlider",
              let text=elements(parts[1]).first,role(text)=="AXSlider" else {
            throw BridgeError("Unsupported knob layout.")
        }
        slider=parts[2]
        display=text
    }
    func read() throws -> (Int,Double) {
        let text=stringAttr(display,"AXValueDescription")
        guard let value=Double(text.prefix(while:{"+-0123456789.".contains($0)})),value.isFinite,
              let raw=rawNumber(slider)?.intValue else {throw BridgeError("Cannot read knob in physical units.")}
        return (raw,value)
    }
    func write(_ n:Int) throws {
        guard rawNumber(slider,"AXEnabled")?.boolValue==true,
              AXUIElementSetAttributeValue(slider,"AXValue" as CFString,NSNumber(value:n)) == .success
        else {throw BridgeError("Logic refused a knob value.")}
        usleep(17000)
        guard try read().0==n else {throw BridgeError("Knob position did not stick.")}
    }
    func set(_ target:Double,_ tolerance:Double,_ check:() throws -> Void) throws {
        var (step,value)=try read()
        guard let lo=rawNumber(slider,"AXMinValue")?.intValue,
              let hi=rawNumber(slider,"AXMaxValue")?.intValue, lo>=0,hi<=10000,lo<hi
        else {throw BridgeError("Unsupported knob range.")}
        var best=step, delta=abs(value-target), slope=1.0, left=lo, right=hi
        let fine=hi>500
        for _ in 0..<16 {
            if delta<=0.00001 || left>right {break}
            if value<target {left=step+1} else {right=step-1}
            if left>right {break}
            let distance=max(-14.0,min(14.0,((target-value)/slope).rounded()))
            let next=fine ? (left+right)/2 : max(left,min(right,step+Int(distance)))
            try check()
            try write(next)
            let previous=value
            value=try read().1
            if value != previous {slope=max(0.001,(value-previous)/Double(next-step))}
            step=next
            if abs(value-target)<delta {delta=abs(value-target);best=step}
        }
        guard delta<=tolerance+0.00001 else {throw BridgeError("Cannot match requested value in this model.")}
        if best != step {try check();try write(best)}
    }
}

extension Session {
    func compressor(_ request:Request) throws -> Object {
        guard let expected=request.window,let n=request.number,let name=request.name,
              let source=request.side_chain,!source.isEmpty else {throw BridgeError("Missing Compressor target.")}
        let plugin=request.plugin ?? "Compressor", nova=plugin=="TDR Nova"
        guard (nova && request.detector==nil && request.auto_release==nil &&
               request.output_gain_db==nil && request.mix_percent==nil) ||
              (plugin=="Compressor" && request.frequency_hz==nil && request.q==nil)
        else {throw BridgeError("Invalid controls for this plug-in.")}
        typealias Spec=(String,String,Double?,ClosedRange<Double>,Double)
        var specs:[Spec] = nova ? [
            ("Band 1 Threshold","threshold_db",request.threshold_db,-50...0,0.2),
            ("Band 1 Ratio","ratio",request.ratio,1...10,0.1),
            ("Band 1 Attack","attack_ms",request.attack_ms,0...100,1),
            ("Band 1 Release","release_ms",request.release_ms,5...1000,5),
            ("Band 1 Frequency","frequency_hz",request.frequency_hz,20...500,1),
            ("Band 1 Q","q",request.q,0.25...3,0.02)] : [
            ("Compressor Threshold","threshold_db",request.threshold_db,-50...0,0.26),
            ("Ratio","ratio",request.ratio,1...10,0.2),
            ("Attack","attack_ms",request.attack_ms,0...100,1),
            ("Release","release_ms",request.release_ms,5...1000,max(2,(request.release_ms ?? 0)*0.05))]
        let output:[Spec] = nova ? [] : [
            ("Output Gain","output_gain_db",request.output_gain_db,-12...12,0.26),
            ("Mix","mix_percent",request.mix_percent,0...100,0.26)]
        guard (specs+output).allSatisfy({$0.3.contains($0.2 ?? $0.3.lowerBound)}),
              ["PEAK","RMS"].contains(request.detector ?? "RMS") else {throw BridgeError("Invalid compressor setting.")}
        let apply=request.apply==true
        let headers=try one(groups(in:panel,named:"tracks header"),"headers")
        func check() throws {
            try validateProject(expected)
            guard let play=transport("play"),state(play)==false,
                  elements(headers,"AXSelectedChildren").compactMap(trackNumber)==[n] else {
                throw BridgeError("Stop playback and select only the target track.")
            }
        }
        try check()
        guard try trackInfo(header(n))["name"] as? String==name else {throw BridgeError("Track name changed.")}
        let sidebar=try one(elements(win).filter{desc($0)=="Inspector"},"inspector")
        let mixer=try one(groups(in:sidebar,named:"mixer",depth:5),"inspector mixer")
        guard let strip=elements(mixer).first(where:{role($0)=="AXLayoutItem"}),!desc(strip).isEmpty
        else {throw BridgeError("No current inspector strip.")}
        let title=desc(strip)
        let insert=try one(elements(strip).filter{role($0)=="AXGroup" && desc($0)==plugin},plugin)
        let bypass=try one(elements(insert).filter{desc($0)=="bypass"},"bypass")
        guard state(bypass)==false else {throw BridgeError("Compressor bypassed or unknown state.")}
        let open=try one(elements(insert).filter{role($0)=="AXButton" && desc($0)=="open"},"Compressor open")
        var result:Object=["window":expected,"plugin":plugin,"number":n,"name":name,"strip":title,"applied":false,"result":"target_checked"]
        if request.allow_editor != true {
            guard !apply else {throw BridgeError("Writing requires allow_editor.")}
            return result
        }
        func dialogs() -> [AX] {elements(root,"AXWindows",48).filter{stringAttr($0,"AXSubrole")=="AXDialog"}}
        guard dialogs().isEmpty else {throw BridgeError("Close other Logic dialogs before using this tool.")}
        try check()
        try pressControl(open)
        var editor:AX?
        for _ in 0..<24 {
            if let dialog=dialogs().first(where:{stringAttr($0,"AXTitle")==title && elements($0).contains(where:{desc($0)=="view"})}) {
                editor=dialog
                break
            }
            usleep(30000)
        }
        guard let w=editor else {throw BridgeError("Cannot identify the opened Compressor window. Check Logic.")}
        let close=try one(elements(w).filter{role($0)=="AXButton" && desc($0)=="close"},"editor close")
        var restore=false
        defer {
            if restore {try? switchView(w,"Editor")}
            if stringAttr(w,"AXTitle")==title {AXUIElementPerformAction(close,"AXPress" as CFString)}
        }
        // Hosted AUs may publish the toolbar before the rest of the window.
        for _ in 0..<15 where chainSource(elements(w))==nil {usleep(25000)}
        if parameterRows(elements(w)).isEmpty {
            try switchView(w,"Controls")
            restore=true
            for _ in 0..<12 {
                if !parameterRows(elements(w)).isEmpty {break}
                usleep(20000)
            }
        }
        let toolbar=elements(w)
        guard chainSource(toolbar)==source else {throw BridgeError("Unexpected side chain: "+(chainSource(toolbar) ?? "unreadable"))}
        result["side_chain"]=source
        let rows=parameterRows(toolbar)
        var controls=[String:[[AX]]]()
        for parts in rows where parts.count>=2 {controls[parameterName(parts[0]),default:[]].append(parts)}
        func row(_ key:String) throws -> [AX] {
            let found=controls[key] ?? []
            guard found.count==1 else {throw BridgeError("Missing or ambiguous Compressor control: "+key)}
            return found[0]
        }
        // Some earlier models omit these rows. Leave existing calls usable and
        // require an unambiguous readable dial before any requested write.
        for spec in output {
            if spec.2 != nil || (try? Dial(row(spec.0)).read()) != nil {
                specs.append(spec)
            }
        }
        let dials=try specs.map{try Dial(row($0.0))}
        let auto:AX?=nova ? nil : try row("Auto Release")[1]
        let buttons=nova ? [] : elements(try row("Peak/RMS")[1])
        func snapshot() throws -> Object {
            var fields:Object=[:]
            if nova {
                let mode=stringAttr(try row("Sidechain Mode")[1],"AXValue")
                let dyn=stringAttr(try row("Band 1 Dyn")[1],"AXValue")
                guard mode=="Ext SC",dyn=="On", state(try row("Band 1 Split")[1])==true,
                      state(try row("Band 1 Active")[1])==true,state(try row("Master bypass")[1])==false,
                      state(try row("Wide Band Dyn")[1])==false else {
                    throw BridgeError("Nova requires Ext SC, Band 1 active, Dyn On, Split, Wide Band Dyn off and bypass off.")
                }
                fields=["mode":mode,"dyn":dyn,"split":true,"type":stringAttr(try row("Band 1 Type")[1],"AXValue")]
            } else {
                guard let auto=auto,let a=state(auto),let active=buttons.first(where:{state($0)==true}) else {
                    throw BridgeError("Unknown detector or Auto Release.")
                }
                fields=["auto_release":a,"detector":label(active),
                        "auto_gain":stringAttr(try row("Auto Gain")[1],"AXValue"),
                        "model":stringAttr(try row("Circuit Type")[1],"AXValue")]
            }
            for (i,s) in specs.enumerated() {fields[s.1]=try dials[i].read().1}
            return fields
        }
        let before=try snapshot()
        result["values"]=before
        result["result"]="read"
        if !apply {return result}
        func verify() throws {
            try check()
            guard desc(strip)==title, stringAttr(w,"AXTitle")==title,chainSource(elements(w))==source,
                  state(bypass)==false else {throw BridgeError("Compressor target changed.")}
        }
        var undo=[() throws -> Void]()
        do {
            if let auto=auto,let target=request.auto_release,state(auto) != target {
                try verify()
                try pressControl(auto)
                guard state(auto)==target else {throw BridgeError("Auto Release did not change.")}
                undo.append{try pressControl(auto)}
            }
            if let target=request.detector,let previous=buttons.first(where:{state($0)==true}),label(previous) != target {
                let b=try one(buttons.filter{role($0)=="AXRadioButton" && label($0)==target},"detector")
                try verify()
                try pressControl(b)
                guard state(b)==true else {throw BridgeError("Detector did not change.")}
                undo.append{try pressControl(previous)}
            }
            for (i,s) in specs.enumerated() {
                guard let target=s.2 else {continue}
                let dial=dials[i], old=try dial.read()
                if old.1==target {continue}
                undo.append{try dial.write(old.0)}
                try dial.set(target,s.4,verify)
            }
            try verify()
            let after=try snapshot()
            for s in specs {
                if let target=s.2 {
                    guard let v=after[s.1] as? Double,abs(v-target)<=s.4+0.00001
                    else {throw BridgeError("Final readback failed for "+s.1)}
                }
            }
            result["values"]=after
            result["before"]=before
            result["applied"] = !undo.isEmpty
            result["result"]=undo.isEmpty ? "already_set":"verified"
            return result
        } catch {
            for revert in undo.reversed() {try? {try verify(); try revert()}()}
            throw BridgeError("\(error) Check values before retrying.")
        }
    }
}
