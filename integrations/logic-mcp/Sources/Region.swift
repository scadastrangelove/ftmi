import ApplicationServices
import Foundation

extension Session {
    // Limit this operation to one selected, final MIDI/audio region. A repeat
    // can extend the song. Never overwrite another region or invoke Paste.
    func regionPlan(_ r:Request) throws -> ([Object],Object) {
        try checkedStrip(r)
        guard let n=r.number,let index=r.offset,index>0,let expected=r.plugin else {
            throw BridgeError("Missing selected region identity.")
        }
        guard state(try automationSwitch())==false else {throw BridgeError("Hide automation before repeating regions.")}
        let area=try one(groups(in:panel,named:"tracks contents"),"Tracks contents")
        let lanes=elements(area,"AXChildren",2001).filter{trackNumber($0) != nil}
        guard lanes.count<=2000 else {throw BridgeError("Too many visible tracks.")}
        var selected=[Int]()
        for lane in lanes {
            if let number=trackNumber(lane) {
                let targets=elements(lane,"AXSelectedChildren",2)
                if !targets.isEmpty {selected += targets.map{_ in number}}
            }
        }
        let page=try regions(n,0,100)
        guard selected==[n],let rows=page["regions"] as? [Object],
              rows.count==index,page["total"] as? Int==index,
              let source=rows.last,source["selected"] as? Bool==true,
              source["description"] as? String==expected,expected.count<180,
              let k=source["kind"] as? String,["MIDI","Audio"].contains(k),
              source["end"] != nil, source["duration"] as? String != "" else {
            throw BridgeError("Select exactly one final region in Tracks. Up to 100 regions per lane.")
        }
        return (rows,source)
    }

    func repeatRegion(_ r:Request) throws -> Object {
        let (before,source)=try regionPlan(r)
        guard let n=r.number else {throw BridgeError("Missing number.")}
        let token=try fingerprint(projectIdentity()+[n,r.name ?? "",before])
        var reply:Object=["token":token,"source":source,"applied":false,"verified":false,"result":"preview",
             "warning":"Logic Edit > Repeat > Once adds a region and may extend the arrangement. Temporarily shows Logic."]
        if r.apply != true {return reply}
        guard token==r.token,menuFrames().isEmpty else {throw BridgeError("Stale region or existing menu.")}
        let old=try focusForMenu(r)
        defer {restoreFocus(old)}
        let refreshed=try regionPlan(r).0
        guard try fingerprint(projectIdentity()+[n,r.name ?? "",refreshed])==token else {throw BridgeError("Region changed.")}
        let edit=try one(studioChildren(panel,3).filter{role($0)=="AXMenuButton" && label($0)=="Edit"},"Tracks Edit menu")
        guard canPress(edit) else {throw BridgeError("Tracks menu unavailable.")}
        DispatchQueue.global().async {_=AXUIElementPerformAction(edit,"AXShowMenu" as CFString)}
        var found:AX?
        for _ in 0..<18 {
            usleep(40000)
            let frames=menuFrames()
            if frames.count==1,let rect=frames.values.first,let m=currentMenu(root,rect){found=m;break}
        }
        guard let menu=found else {throw BridgeError("Missing Tracks menu. Check the screen.")}
        var pressed=false
        defer {if !pressed {try? action(menu,"AXCancel")}}
        let repeatItem=try one(elements(menu).filter{label($0)=="Repeat"},"Repeat")
        let sub=try one(elements(repeatItem).filter{role($0)=="AXMenu"},"Repeat submenu")
        try action(repeatItem)
        usleep(180000)
        let once=try one(elements(sub).filter{label($0)=="Once"},"Once")
        guard canPress(once),rawNumber(root,"AXFrontmost")?.boolValue==true,
              try fingerprint(projectIdentity()+[n,r.name ?? "",regionPlan(r).0])==token else {
            throw BridgeError("Selection or menu changed.")
        }
        pressed=true
        let rc=AXUIElementPerformAction(once,"AXPress" as CFString)
        reply["menu_action_code"]=rc.rawValue
        reply["applied"]=rc == .success
        reply["result"]="check_regions"
        for _ in 0..<15 {
            usleep(90000)
            try validateProject(title)
            let page=try regions(n,0,100)
            guard page["total"] as? Int==before.count+1 else {continue}
            let extra=try regions(n,before.count,1)["regions"] as? [Object]
            if let x=extra?.first {
                reply["observed"]=x
                if x["kind"] as? String==source["kind"] as? String,
                   x["duration"] as? String==source["duration"] as? String,
                   x["start"] as? String==source["end"] as? String {
                    reply["verified"]=true
                    reply["result"]="adjacent_region"
                }
            }
            break
        }
        return reply
    }
}
