import ApplicationServices
import Foundation

// Reuse the same Controls rows and physical-unit dial reader as logic_compressor.

extension Session {
    func editControls(_ r:Request, _ settings:Object)throws -> Object {
        try checkedStrip(r)
        guard let expected=r.window,let n=r.number,let plug=r.plugin,let channel=r.inspector_name else {throw BridgeError("Missing channel or plug-in.")}
        let strip=try mixStrip(r)
        let insert=try namedInsert(strip,plug,r.insert_index)
        let bypass=try one(elements(insert).filter{desc($0)=="bypass"},"bypass")
        guard state(bypass)==false else {throw BridgeError("Bypass")}
        let open=try one(elements(insert).filter{role($0)=="AXButton" && desc($0)=="open"},"open")
        func editors()->[AX] {
            let visible=elements(root,"AXWindows",48).filter{stringAttr($0,"AXSubrole")=="AXDialog"}
            if !visible.isEmpty {return visible}
            for key in ["AXFocusedWindow","AXFocusedUIElement"] {if let v=child(root,key),stringAttr(v,"AXSubrole")=="AXDialog"{return [v]}}
            return []
        }
        try pressControl(open)
        var ed:AX?
        for _ in 0..<32 {
            ed=editors().first(where:{stringAttr($0,"AXTitle")==channel && elements($0).contains(where:{desc($0)=="view"})})
            if ed != nil {break}
            usleep(24000)
        }
        guard let w=ed else{throw BridgeError("no identifiable editor")}
        let close=try one(elements(w).filter{role($0)=="AXButton" && desc($0)=="close"},"editor close")
        var restore=false
        defer {
            if restore {try? switchView(w,"Editor")}
            if stringAttr(w,"AXTitle")==channel {AXUIElementPerformAction(close,"AXPress" as CFString)}
            usleep(85000)
        }
        if parameterRows(elements(w)).isEmpty {
                try switchView(w,"Controls")
                restore=true
                for _ in 0..<15 {if !parameterRows(elements(w)).isEmpty {break};usleep(25000)}
        }
        func check()throws{
                try validateProject(expected)
                guard let play=transport("play"),state(play)==false,let current=editors().first,CFEqual(current,w),
                    stringAttr(w,"AXTitle")==channel,try inspector()["selected_track_numbers"] as? [Int]==[n] else{throw BridgeError("context changed")}
        }
        func info(_ p:[AX])->Object {
            var m:Object=["key":parameterName(p[0]),"type":p.dropFirst().map(role)]
            if let dial=try? Dial(p) {
                m["display"]=stringAttr(dial.display,"AXValueDescription")
                m["step"]=rawNumber(dial.slider);m["min"]=rawNumber(dial.slider,"AXMinValue");m["max"]=rawNumber(dial.slider,"AXMaxValue")
            } else if p.count>1 {
                let v=p[1]
                m["value"]=stringAttr(v,"AXValue");m["description"]=desc(v);m["label"]=label(v);m["on"]=state(v)
                m["items"]=elements(v).map{ [label($0),desc($0),stringAttr($0,"AXValueDescription"),rawNumber($0)?.stringValue ?? ""] }
            }
            return m
        }
        try check()
        let rows=parameterRows(elements(w)).filter{$0.count>=2}
        guard !rows.isEmpty else {throw BridgeError("missing controls")}
        let ctrl=Dictionary(grouping:rows,by:{parameterName($0[0])})
        var list=settings.keys.sorted()
        for k in ["Dry","Wet","Auto Gain","Auto Release","Gain-Q coupling","Low Cut On/Off","High Cut On/Off"] where list.contains(k) {
            list.removeAll(where:{$0==k});list.insert(k,at:0)
        }
        for key in list {
            guard let candidates=ctrl[key], candidates.count==1,let item=candidates.first else {throw BridgeError("Missing or repeated control: "+key)}
            if let number=settings[key] as? NSNumber {
                if CFGetTypeID(number)==CFBooleanGetTypeID() {
                    guard role(item[1])=="AXCheckBox",state(item[1]) != nil else {throw BridgeError("Not a switch: "+key)}
                } else {_ = try Dial(item).read()}
            } else if role(item[1]) != "AXPopUpButton" || !(settings[key] is String) {throw BridgeError("Not a menu: "+key)}
        }
        for key in list {
            guard let vals=ctrl[key],vals.count==1,let row=vals.first else {throw BridgeError("unknown or repeated parameter "+key)}
            try check()
            let node=row[1]
            if role(node)=="AXPopUpButton",let target=settings[key] as? String {
                if stringAttr(node,"AXValue") != target {
                    guard menuFrames().isEmpty else{throw BridgeError("existing popup")}
                    DispatchQueue.global().async { _=AXUIElementPerformAction(node,"AXPress" as CFString) }
                    var found:AX?
                    for _ in 0..<20 {
                        usleep(30000)
                        if let m=elements(node).first(where:{role($0)=="AXMenu"}) {found=m;break}
                        if let rect=menuFrames().values.first,let m=currentMenu(root,rect) {found=m;break}
                    }
                    guard let menu=found else{throw BridgeError("missing "+key+" menu "+String(describing:menuFrames()))}
                    let items=elements(menu)
                    guard let choice=items.first(where:{label($0)==target}) else{
                        AXUIElementPerformAction(menu,"AXCancel" as CFString)
                        throw BridgeError(key+" options "+items.map(label).joined(separator:"/"))
                    }
                    try pressControl(choice)
                    guard stringAttr(node,"AXValue")==target else{throw BridgeError("menu "+key)}
                }
            } else if role(node)=="AXCheckBox",let target=settings[key] as? Bool {
                if state(node) != target {try pressControl(node)}
                guard state(node)==target else{throw BridgeError(key+" switch")}
            } else if let target=settings[key] as? Double {
                let dial=try Dial(row)
                let tol=controlTolerance(key,target)
                let original=try dial.read().0
                do {try dial.set(target,tol,{try check()})}
                catch {
                    if (try? check()) != nil {try? dial.write(original)}
                    throw BridgeError(key+" wanted "+String(target)+" got "+stringAttr(dial.display,"AXValueDescription")+" "+String(describing:error))}
            } else {throw BridgeError("unsupported "+key)}
        }
        try check()

        let values=parameterRows(elements(w)).filter{$0.count>=2}.map(info)
        for key in list {
            let actual=try oneControl(values,key)
            if let s=settings[key] as? String {
                guard actual["value"] as? String==s else {throw BridgeError("Menu readback changed: "+key)}
            } else if let x=settings[key] as? NSNumber {
                if CFGetTypeID(x)==CFBooleanGetTypeID() {
                    guard actual["on"] as? Bool==x.boolValue else {throw BridgeError("Switch readback changed: "+key)}
                } else {
                    guard let text=actual["display"] as? String,let y=Double(text.prefix(while:{"+-0123456789.".contains($0)})),
                                            abs(y-x.doubleValue)<=controlTolerance(key,x.doubleValue)+1e-5 else {throw BridgeError("Dial readback changed: "+key)}
                }
            }
        }
        return ["track":n,"plugin":plug,"channel":channel,"controls":values,"sidechain":chainSource(elements(w)) ?? ""]
    }
}
