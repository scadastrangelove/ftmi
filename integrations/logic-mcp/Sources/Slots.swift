import AppKit
import ApplicationServices
import Foundation

// Locate only the new pop-up owned by this Logic process. Hit testing resolves
// AX elements by role. Selection always uses exact menu titles and AXPress.
func menuFrames() -> [Int:CGRect] {
    guard let pid=logicProcess()?.processIdentifier,
          let rows=CGWindowListCopyWindowInfo([.optionOnScreenOnly],kCGNullWindowID) as? [Object] else {return [:]}
    var found=[Int:CGRect]()
    for row in rows where (row["kCGWindowOwnerPID"] as? Int32)==pid && (row["kCGWindowLayer"] as? Int)==101 {
        if let n=row["kCGWindowNumber"] as? Int,let bounds=row["kCGWindowBounds"] as? [String:CGFloat],
           let x=bounds["X"],let y=bounds["Y"],let w=bounds["Width"],let h=bounds["Height"] {
            found[n]=CGRect(x:x,y:y,width:w,height:h)
        }
    }
    return found
}

func currentMenu(_ root:AX, _ bounds:CGRect) -> AX? {
    for dy in [18.0,34.0,bounds.height/2] {
        var item:AX?
        if AXUIElementCopyElementAtPosition(root, Float(bounds.midX),Float(bounds.minY+dy),&item) != .success {continue}
        for _ in 0..<4 {
            guard let el=item else {break}
            if role(el)=="AXMenu" {return el}
            item=child(el,"AXParent")
        }
    }
    return nil
}

extension Session {
    func insertSlot(_ kind:String, _ index:Int=0) throws -> (AX,String?) {
        let sidebar=try one(elements(win).filter{desc($0)=="Inspector"},"visible Inspector")
        let mixer=try one(groups(in:sidebar,named:"mixer",depth:5),"Inspector mixer")
        guard let strip=elements(mixer).filter({role($0)=="AXLayoutItem"}).dropFirst(index).first else {throw BridgeError("Missing selected strip.")}
        let controls=elements(strip)
        if kind=="effect",let slot=controls.last(where:{role($0)=="AXButton" && desc($0)=="audio plug-in"}) {
            return (slot,nil)
        }
        if kind=="instrument",let i=controls.firstIndex(where:{desc($0)=="MIDI plug-in"}),i>0 {
            var item=controls[i-1]
            // Some 10.6.2 strips show the Library target between instrument and MIDI FX.
            if i>=2,role(item)=="AXButton",desc(item)=="library indicator, "+desc(controls[i-2]) {
                item=controls[i-2]
            }
            if role(item)=="AXButton",["instrument","instrument plug-in","software instrument"].contains(desc(item).lowercased()) {return (item,nil)}
            let buttons=elements(item)
            if role(item)=="AXGroup",buttons.contains(where:{desc($0)=="open"}),
               let list=buttons.first(where:{desc($0)=="list"}) {return (list,desc(item))}
        }
        throw BridgeError("No matching empty FX slot or identifiable instrument. Check the selected strip.")
    }

    func insertPlugin(_ r:Request) throws -> Object {
        try checkedStrip(r)
        guard let kind=r.kind,let n=r.number,let name=r.name,
              kind=="effect" || r.inspector_name==nil else {throw BridgeError("Invalid insert target.")}
        let channel=r.inspector_name ?? name
        let index=r.target=="output" ? 1:0
        guard index==0 || (kind=="effect" && channel=="Stereo Out") else {throw BridgeError("Use the visible Stereo Out for output effects.")}
        func currentFX() throws -> [Object] {
            let info=try inspector()
            guard !channel.isEmpty,info["selected_track_numbers"] as? [Int]==[n],
                  let data=info["inspector_strips"] as? [Object],
                  let strip=data.dropFirst(index).first,strip["name"] as? String==channel,
                  let fx=strip["inserts"] as? [Object] else {
                throw BridgeError("Strip changed. Check the selected header and the first logic_inspector strip. For effects supply its exact inspector_name if different.")
            }
            return fx
        }
        let fx=try currentFX()
        let (button,existing)=try insertSlot(kind,index)
        let path=r.menu ?? []
        func signature(_ inserts:[Object]) throws -> String {
            try fingerprint(projectIdentity()+[kind,n,name,channel,index,inserts,existing ?? "",path,r.plugin ?? ""])
        }
        let token=try signature(fx)
        var reply:Object=["token":token,"track_name":name,"inspector_name":channel,"before":fx,"existing_instrument":existing ?? "","requested":path,"result":"preview",
                          "applied":false,"verified":false,"warning":"Opens a temporary menu. Loading a plug-in may open an editor and run vendor code."]
        guard r.apply==true else {return reply}
        guard token==r.token,menuFrames().isEmpty,
              (existing == nil || path.isEmpty || existing==r.plugin) else {
            throw BridgeError("Refresh the slot and confirm any instrument being replaced by exact name.")
        }
        let old=try focusForMenu(r)
        defer {restoreFocus(old)}
        try checkedStrip(r)
        guard try signature(currentFX())==token,CFEqual(try insertSlot(kind,index).0,button),menuFrames().isEmpty else {throw BridgeError("Slot changed.")}
        // The AXPress RPC may block until the menu closes.
        DispatchQueue.global().async { _=AXUIElementPerformAction(button,"AXPress" as CFString) }
        var opened:AX?
        for _ in 0..<18 {
            usleep(40000)
            let frames=menuFrames()
            if frames.count==1,let rect=frames.values.first,let found=currentMenu(root,rect) {opened=found;break}
        }
        guard let menu=opened else {throw BridgeError("No identifiable Logic menu. Check the screen before continuing.")}
        var pressed=false
        defer {if !pressed {try? action(menu,"AXCancel");usleep(50000)}}
        var choices=[[String]]()
        func collect(_ m:AX,_ parent:[String]) {
            if parent.count>=6 || choices.count>=4096 {return}
            for el in elements(m,"AXChildren",512) where role(el)=="AXMenuItem" {
                let t=stringAttr(el,"AXTitle")
                if t.isEmpty || t.hasPrefix("No Plug-in") || t.hasPrefix("No Instrument") || t.hasSuffix("…") || t.count>=180 || rawNumber(el,"AXEnabled")?.boolValue != true {continue}
                let full=parent+[t]
                if let sub=elements(el).first(where:{role($0)=="AXMenu"}) {collect(sub,full)}
                else if full.count>=2 {choices.append(full)}
            }
        }
        if path.isEmpty {
            collect(menu,[])
            let query=(r.control ?? "").lowercased()
            let matches=choices.filter{query.isEmpty || $0.joined(separator:" ").lowercased().contains(query)}
            reply["choices"]=Array(matches.dropFirst(r.offset ?? 0).prefix(100))
            reply["matches"]=matches.count
            reply["result"]="catalog"
            return reply
        }
        guard path.count>=2,path.count<=6,path.allSatisfy({!$0.isEmpty && !$0.hasPrefix("No ") && !$0.hasSuffix("…")}) else {throw BridgeError("Choose the exact menu path including format.")}
        var current=menu
        for (i,t) in path.enumerated() {
            var candidates=elements(current,"AXChildren",512).filter{role($0)=="AXMenuItem" && stringAttr($0,"AXTitle")==t && rawNumber($0,"AXEnabled")?.boolValue==true}
            // Logic may repeat built-in instruments in the recent instruments section.
            // Require identical format lists and an exact enabled leaf in both menus.
            if kind=="instrument",i==0,["Alchemy","Drum Kit Designer"].contains(t),
               path==[t,"Stereo"],candidates.count==2 {
                let menus=candidates.map{elements($0).filter{role($0)=="AXMenu"}}
                if menus.allSatisfy({$0.count==1}) {
                    let formats=menus.map{elements($0[0],"AXChildren",512).filter{
                        role($0)=="AXMenuItem" && rawNumber($0,"AXEnabled")?.boolValue==true && elements($0).isEmpty
                    }.map{stringAttr($0,"AXTitle")}}
                    if formats[0]==formats[1],formats[0].filter({$0=="Stereo"}).count==1 {
                        candidates.removeFirst()
                    }
                }
            }
            let x=try one(candidates,"enabled "+t)
            if i<path.count-1 {
                current=try one(elements(x).filter{role($0)=="AXMenu"},"submenu")
                try action(x)
                usleep(175000)
                continue
            }
            guard elements(x).isEmpty,canPress(x),rawNumber(root,"AXFrontmost")?.boolValue==true else {throw BridgeError("Unconfirmed menu leaf.")}
            try checkedStrip(r)
            guard try signature(currentFX())==token,CFEqual(try insertSlot(kind,index).0,button) else {throw BridgeError("Slot changed while the menu was open.")}
            pressed=true
            let rc = AXUIElementPerformAction(x,"AXPress" as CFString)
            reply["menu_action_code"]=rc.rawValue
        }
        reply["applied"]=(reply["menu_action_code"] as? Int32)==0
        reply["result"]="check_strip"
        for _ in 0..<20 {
            usleep(100000)
            guard let s=try? Session(),s.title==title,CFEqual(s.win,win),
                  let h=try? s.header(n),kind != "effect" || s.trackInfo(h)["name"] as? String==name,
                  let ins=try? s.inspector(),ins["selected_track_numbers"] as? [Int]==[n],
                  let rows=ins["inspector_strips"] as? [Object],let new=rows.dropFirst(index).first,
                  kind != "effect" || new["name"] as? String==channel,
                  let changed=new["inserts"] as? [Object] else {continue}
            reply["observed"]=changed
            let names=fx.compactMap{$0["name"] as? String}
            var remaining=changed.compactMap{$0["name"] as? String}
            for t in names {if let i=remaining.firstIndex(of:t){remaining.remove(at:i)}}
            guard remaining.count==1 else {continue}
            let actual=remaining[0]
            reply["added"]=actual
            let full=path[path.count-2].components(separatedBy:"  (").first ?? ""
            let expected=["Direction Mixer":"DirMix","Adaptive Limiter":"AdLimit","Drum Kit Designer":"Drum Kit"][full] ?? full
            var prior=names
            if let old=existing,let pos=prior.firstIndex(of:old) {prior.remove(at:pos)}
            var currentNames=changed.compactMap{$0["name"] as? String}
            if let pos=currentNames.firstIndex(of:actual){currentNames.remove(at:pos)}
            reply["verified"]=actual==expected && prior==currentNames && new["name"] as? String==channel
            reply["result"]=actual==expected ? "readback":"check_abbreviated_name"
            if let newName=new["name"] as? String,!newName.isEmpty {
                var close=r
                close.name=newName
                close.apply=true
                if index==1 || name != newName {
                    let editors=elements(root,"AXWindows").filter{stringAttr($0,"AXSubrole")=="AXDialog" && stringAttr($0,"AXTitle")==newName && elements($0).contains(where:{desc($0)=="view"})}
                    if editors.count==1,let closeButton=elements(editors[0]).first(where:{desc($0)=="close"}) {try action(closeButton)}
                } else {
                    do {reply["editor"]=try s.padEditor(close)} catch {reply["editor_warning"]=String(describing:error)}
                }
            }
            break
        }
        return reply
    }
}
