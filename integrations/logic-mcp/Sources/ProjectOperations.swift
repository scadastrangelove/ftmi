import AppKit
import ApplicationServices
import Foundation

func setText(_ field:AX, _ text:String) throws {
    guard role(field)=="AXTextField",!text.isEmpty,
          AXUIElementSetAttributeValue(field,"AXValue" as CFString,text as CFString) == .success,
          stringAttr(field,"AXValue")==text else {throw BridgeError("Text field did not retain the requested value.")}
}

extension Session {
    func waitWindow(_ test:(AX)->Bool, _ attempts:Int=45) throws -> AX {
        for _ in 0..<attempts {
            usleep(65000)
            let candidates=elements(root,"AXWindows",48).filter(test)
            if candidates.count==1 {return candidates[0]}
        }
        throw BridgeError("Expected Logic window did not appear. Inspect the active project and dialogs.")
    }

    func projectOperation(_ r:Request) throws -> Object {
        let expected=r.window ?? ""
        func check() throws {
            try validateProject(expected)
            guard let play=transport("play"),state(play)==false,
                  !elements(root,"AXWindows").contains(where:{stringAttr($0,"AXSubrole")=="AXDialog"}),
                  menuFrames().isEmpty else {throw BridgeError("Stop playback and close open dialogs or menus.")}
        }
        try check()
        let live=try summary()
        guard let path=live["project_path"] as? String else {throw BridgeError("Use a saved Logic project.")}
        let op=r.kind ?? r.action
        let tick=try? LogicPosition(self).tick()
        let group=try one(groups(in:panel,named:"tracks header"),"tracks header")
        let selection=elements(group,"AXSelectedChildren",100).compactMap(trackNumber)
        if let n=r.number {
            guard try trackInfo(header(n))["name"] as? String==r.name else {throw BridgeError("Check track number and name.")}
        }
        let fields:[Any]=[r.action,op,r.destination ?? "",r.save_current ?? false,r.number ?? -1,r.name ?? "",r.stamp ?? "",r.path ?? "",r.frames ?? 0,r.rate ?? 0,r.depth ?? 0,r.value ?? -1,tick ?? -1,selection,try headerIDs()]
        let token=try fingerprint(projectIdentity()+fields)
        var reply:Object=["result":"preview","applied":false,"verified":false,"operation":op,"token":token,"session":live,"selected":selection,"tick":tick ?? -1]
        if r.action=="import_audio" || r.action=="bounce" {
            try checkedStrip(r)
            if r.action=="import_audio" {
                guard state(try automationSwitch())==false else {throw BridgeError("Hide automation before importing audio.")}
                guard let n=r.number,try regions(n,0,1)["total"] as? Int==0,tick==r.value else {throw BridgeError("Use an empty track at the exact requested playhead tick.")}
            } else {
                guard live["cycle"] as? Bool==true else {throw BridgeError("Enable the desired cycle range.")}
                _=try mixStrip(r)
            }
        }
        guard r.apply==true else {return reply}
        guard r.token==token else {throw BridgeError("Refresh the project operation preview.")}
        // These AX operations never move or click the pointer. Key, click
        // and scroll activity still interrupts a foreground operation.
        let input=try InputGuard(pointer:false)
        let old=try focusForMenu(r)
        defer {restoreFocus(old)}
        try check()
        try input.check()
        if r.action=="track_edit",let n=r.number {
            if op=="select" {
                let target=try header(n)
                func selected() -> [AX] {elements(group,"AXSelectedChildren",2001)}
                func select(_ items:[AX]) throws {
                    try check()
                    try input.check()
                    guard AXUIElementSetAttributeValue(group,"AXSelectedChildren" as CFString,items as CFArray) == .success else {throw BridgeError("Selection unavailable.")}
                    usleep(220000)
                }
                if selection != [n] {
                    try select([target])
                    // Some Logic builds add the header to the previous selection.
                    let current=selected()
                    if current.count>1,current.contains(where:{CFEqual($0,target)}),
                       Set(current.compactMap(trackNumber))==Set(selection+[n]) {
                        try select(current.filter{!CFEqual($0,target)})
                    }
                }
                guard selected().compactMap(trackNumber)==[n] else {throw BridgeError("Check track selection before continuing.")}
                reply["selection"]=[n]
            } else if op=="seek",let requested=r.value {
                try checkedStrip(r)
                let ruler=try LogicPosition(self)
                let target=try ruler.target(requested)
                try seek(target,r,Date().addingTimeInterval(32),input)
                try check()
                let observed=try LogicPosition(self).tick()
                guard observed==requested else {throw BridgeError("Check playhead after seeking.")}
                reply["observed_tick"]=observed
            } else if op=="hide_automation" || op=="show_automation" {
                try checkedStrip(r)
                let toggle=try automationSwitch()
                guard let shown=state(toggle) else {throw BridgeError("Unknown automation visibility.")}
                let target=op=="show_automation"
                if shown != target {try action(toggle);usleep(300000)}
                guard try state(automationSwitch())==target else {throw BridgeError("Check automation display.")}
                reply["automation_visible"]=target
            } else if op=="rename",let newName=r.destination {
                try checkedStrip(r)
                try action(menuCommand(["Track","Rename Track"]))
                usleep(220000)
                guard let field=child(root,"AXFocusedUIElement"),stringAttr(field,"AXValue")==r.name else {throw BridgeError("Unexpected track rename field.")}
                try setText(field,newName)
                _=AXUIElementPerformAction(field,"AXConfirm" as CFString)
                usleep(250000)
                guard try trackInfo(header(n))["name"] as? String==newName else {throw BridgeError("Check track name.")}
            } else {throw BridgeError("Use one selected track.")}
            reply["track"]=try trackInfo(header(n))
        } else if r.action=="alternative" {
            if op=="save" || r.save_current==true {
                try action(menuCommand(["File","Save"]))
                usleep(720000)
                try check()
                guard rawNumber(win,"AXDocumentEdited")?.boolValue != true else {throw BridgeError("Save is pending.")}
                reply["save_sent"]=true
            }
            if op=="left_locator" || op=="right_locator" {
                try action(menuCommand(["Navigate","Go To",op=="left_locator" ? "Left Locator":"Right Locator"]))
                usleep(250000)
                reply["observed_tick"]=try LogicPosition(self).tick()
            } else if op != "save",let dest=r.destination {
                if r.save_current != true {throw BridgeError("Allow saving the current alternative before creating or switching.")}
                let parent=try menuCommand(["File","Project Alternatives"])
                try action(parent)
                usleep(260000)
                let menu=try one(elements(parent).filter{role($0)=="AXMenu"},"alternatives submenu")
                let variants=elements(menu).filter{stringAttr($0,"AXIdentifier")=="switchToVariant:"}
                let names=variants.map(label)
                guard !names.isEmpty else {throw BridgeError("No accessible project alternatives.")}
                try check()
                if op=="rename" {
                    let current=names.filter{expected.hasSuffix(" - "+$0+" - Tracks")}
                    guard current.count==1,!names.contains(dest) else {throw BridgeError("Check current alternative and choose an unused name.")}
                    try renameAlternative(current[0],dest)
                } else if op=="new" {
                    guard !names.contains(dest) else {throw BridgeError("Alternative already exists.")}
                    sendPress(try menuCommand(["File","Project Alternatives","New Alternative…"]))
                    let sheet=try waitWindow({label($0)=="Save as new Alternative"})
                    let field=try one(elements(sheet).filter{role($0)=="AXTextField"},"new alternative name")
                    try setText(field,dest)
                    sendPress(try one(elements(sheet).filter{label($0)=="OK"},"OK"))
                } else if op=="switch" {
                    let choice=try one(variants.filter{label($0)==dest},"alternative "+dest)
                    guard !expected.hasSuffix(" - "+dest+" - Tracks") else {throw BridgeError("Already using this alternative.")}
                    sendPress(choice)
                } else {throw BridgeError("Invalid alternative operation.")}
                var updated=false
                for _ in 0..<170 {
                    usleep(130000)
                    if let s=try? Session(),s.title.hasSuffix(" - "+dest+" - Tracks"),
                       let now=try? s.summary(),now["project_path"] as? String==path,
                       !elements(root,"AXWindows").contains(where:{stringAttr($0,"AXSubrole")=="AXDialog"}) {
                        reply["observed"]=now
                        updated=true
                        break
                    }
                }
                guard updated else {throw BridgeError("Alternative switch or creation was not confirmed. Inspect dialogs and logic_session.")}
            }
        } else {
            return try audioPanel(r,reply)
        }
        reply["verified"]=true
        reply["applied"]=true
        reply["result"]="readback"
        return reply
    }

    private func renameAlternative(_ current:String,_ destination:String) throws {
        sendPress(try menuCommand(["File","Project Alternatives","Edit Alternatives…"]))
        let editor=try waitWindow({label($0)=="Edit Project Alternatives"})
        let done=try one(elements(editor).filter{label($0)=="Done"},"Done")
        let table=try one(studioChildren(editor,3).filter{role($0)=="AXTable"},"alternatives table")
        func matches(_ name:String) -> [AX] {
            elements(table,"AXRows",1000).filter{row in
                elements(row).flatMap{[$0]+elements($0)}.contains(where:{
                    ["AXTextField","AXStaticText"].contains(role($0)) && stringAttr($0,"AXValue")==name
                })
            }
        }
        let row=try one(matches(current),"current alternative")
        guard matches(destination).isEmpty,
              AXUIElementSetAttributeValue(table,"AXSelectedRows" as CFString,[row] as CFArray) == .success else {throw BridgeError("Unable to select current alternative.")}
        usleep(160000)
        let selected=elements(table,"AXSelectedRows")
        guard selected.count==1,CFEqual(selected[0],row) else {throw BridgeError("Check selection in Edit Project Alternatives.")}
        try action(one(elements(editor).filter{label($0)=="Rename"},"Rename"))
        usleep(180000)
        guard let field=child(root,"AXFocusedUIElement"),stringAttr(field,"AXValue")==current else {throw BridgeError("Check alternative rename field.")}
        try setText(field,destination)
        _=AXUIElementPerformAction(field,"AXConfirm" as CFString)
        usleep(180000)
        guard matches(destination).count==1 else {throw BridgeError("Unconfirmed alternative name.")}
        try action(done)
    }
}
