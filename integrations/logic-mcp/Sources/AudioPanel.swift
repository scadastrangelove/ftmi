import AppKit
import ApplicationServices
import Foundation

extension Session {
    func audioPanel(_ r:Request,_ initial:Object) throws -> Object {
        guard let path=r.path,let n=r.number,let rate=r.rate,let depth=r.depth,let frames=r.frames else {throw BridgeError("Missing PCM format.")}
        let file=URL(fileURLWithPath:path)
        let fm=FileManager.default
        let exporting=r.action=="bounce"
        var reply=initial
        try nativeFocus(r)
        func dialog(_ id:String) throws -> AX {
            let panel=try waitWindow({stringAttr($0,"AXIdentifier")==id})
            usleep(300000)
            return panel
        }
        func ensure(_ panel:AX) throws {
            guard rawNumber(root,"AXFrontmost")?.boolValue==true,
                  stringAttr(win,"AXTitle")==title,
                  elements(root,"AXWindows").contains(where:{CFEqual($0,panel)}) else {throw BridgeError("File panel changed.")}
        }
        func button(_ panel:AX,_ name:String) throws -> AX {
            try one(elements(panel).filter{role($0)=="AXButton" && label($0)==name && canPress($0)},name)
        }
        func cancel(_ panel:AX) {
            if let stop=try? button(panel,"Cancel") {try? action(stop)}
        }
        func directory(_ panel:AX) throws -> URL {
            let rows=elements(panel)
            let whereButton=try one(rows.filter{role($0)=="AXPopUpButton" && (desc($0)=="Where:" || stringAttr($0,"AXIdentifier")=="where popup")},"Where folder")
            let folder=stringAttr(whereButton,"AXValue")
            let actual=r.destination ?? (CFPreferencesCopyAppValue("NSNavLastRootDirectory" as CFString,"com.apple.logic10" as CFString) as? String) ?? ""
            let url=URL(fileURLWithPath:(actual as NSString).expandingTildeInPath,isDirectory:true)
            guard !actual.isEmpty,url.lastPathComponent==folder,fm.isWritableFile(atPath:url.path) else {
                throw BridgeError("Supply the absolute panel_directory for the visible folder “"+folder+"”.")
            }
            return url
        }
        if exporting {
            guard !fm.fileExists(atPath:path),let project=initial["session"] as? Object,
                  let projectPath=project["project_path"] as? String else {throw BridgeError("Choose a new file in a saved project.")}
            let name=URL(fileURLWithPath:projectPath).deletingPathExtension().lastPathComponent
            let bounce=try one(elements(try mixStrip(r)).filter{desc($0)=="bounce"},"bounce")
            sendPress(bounce)
            let panel=try waitWindow({label($0)=="Bounce “"+name+"”"})
            usleep(400000)
            var submitted=false
            defer {if !submitted {cancel(panel)}}
            let rows=studioChildren(panel,3)
            let table=try one(rows.filter{role($0)=="AXTable"},"bounce formats")
            let flags=elements(table).filter{role($0)=="AXRow"}.compactMap{elements($0).first.flatMap(state)}
            let settings=rows.filter{role($0)=="AXPopUpButton"}.map{stringAttr($0,"AXValue")}
            let bounds=rows.filter{role($0)=="AXGroup" && label($0).contains("\t")}.map{label($0).split(separator:"\t").map(String.init)}
            let checks=rows.filter{role($0)=="AXCheckBox"}
            guard flags==[true,false,false,false],settings.sorted()==["Wave","Interleaved",String(rate),String(depth)+" Bit","None","Off"].sorted(),
                  checks.count>=3,checks.allSatisfy({state($0)==false}),bounds.count==2,
                  rows.contains(where:{label($0)=="Offline" && state($0)==true}) else {
                throw BridgeError("Check PCM-only Wave, Interleaved, rate, depth, Offline, dither None, normalization Off and unchecked options. Observed "+String(describing:[flags,settings,bounds] as [Any]))
            }
            reply["range"]=bounds
            try ensure(panel)
            sendPress(try button(panel,"OK"))
            submitted=true
            let save=try dialog("save-panel")
            var started=false
            defer {if !started {cancel(save)}}
            let dir=try directory(save)
            let unique="FTMI-"+UUID().uuidString
            let temp=dir.appendingPathComponent(unique+".wav")
            let field=try one(elements(save).filter{stringAttr($0,"AXIdentifier")=="saveAsNameTextField"},"save name")
            try setText(field,unique)
            try ensure(save)
            guard !fm.fileExists(atPath:temp.path),!fm.fileExists(atPath:path) else {throw BridgeError("Destination exists.")}
            sendPress(try button(save,"Bounce"))
            started=true
            let size=Int64(frames)*2*Int64(depth/8)
            let deadline=Date().addingTimeInterval(268)
            var stable=0,previous:Int64=0
            while Date()<deadline {
                usleep(320000)
                let bytes=((try? fm.attributesOfItem(atPath:temp.path)[.size]) as? NSNumber)?.int64Value ?? 0
                if bytes>44 && bytes==previous && (try? checkedStrip(r)) != nil {stable+=1} else {stable=0}
                previous=bytes
                if stable>=4 && (bytes>=size || stable>=10) {
                    try fm.moveItem(at:temp,to:file)
                    reply["result"]="rendered"
                    reply["applied"]=true
                    return reply
                }
                if bytes==0 && deadline.timeIntervalSinceNow<250 {break}
            }
            throw BridgeError("Bounce not confirmed. Inspect "+temp.path+" and Logic before retrying.")
        }
        let ruler=try LogicPosition(self)
        let before=try headerIDs()
        let position=ruler.display
        let info=try inspector()["inspector_strips"] as? [Object]
        guard let strip=info?.first,["Mono","Stereo"].contains(strip["format"] as? String ?? ""),
              strip["monitoring"] as? Bool==false,strip["record"] as? Bool != true else {throw BridgeError("Choose an unarmed audio track with monitoring off.")}
        let folder=file.deletingLastPathComponent()
        var pending:URL?
        func stage(_ parent:URL) throws -> URL {
            let item=parent.appendingPathComponent("FTMI-"+UUID().uuidString)
            try fm.createSymbolicLink(at:item,withDestinationURL:folder)
            pending=item
            return item
        }
        defer {
            if let link=pending,(try? fm.destinationOfSymbolicLink(atPath:link.path))==folder.path {try? fm.removeItem(at:link)}
        }
        if let location=r.destination {
            let base=URL(fileURLWithPath:location,isDirectory:true)
            if base.standardizedFileURL != folder.standardizedFileURL {_=try stage(base)}
        }
        sendPress(try menuCommand(["File","Import","Audio File…"]))
        let panel=try dialog("open-panel")
        var started=false
        defer {if !started {cancel(panel)}}
        let dir=try directory(panel)
        func choose(_ name:String) throws {
            try ensure(panel)
            let list=try one(studioChildren(panel,6).filter{role($0)=="AXOutline" && stringAttr($0,"AXIdentifier")=="ListView"},"file list (use List view)")
            let matches=elements(list,"AXRows",4096).filter{row in
                guard let cell=elements(row).first else {return false}
                return elements(cell).contains(where:{role($0)=="AXTextField" && stringAttr($0,"AXValue")==name})
            }
            guard matches.count==1 else {throw BridgeError("Expected one matching filename. List rows: "+String(elements(list,"AXRows",4096).count)+", matches: "+String(matches.count)+". Check panel_directory and file extensions.")}
            let target=matches[0]
            guard AXUIElementSetAttributeValue(list,"AXSelectedRows" as CFString,[target] as CFArray) == .success else {throw BridgeError("Cannot select file.")}
            usleep(200000)
            let selection=elements(list,"AXSelectedRows")
            guard selection.count==1,CFEqual(selection[0],target) else {throw BridgeError("File selection changed.")}
            try ensure(panel)
            sendPress(try button(panel,"Open"))
        }
        // Navigate by a unique folder alias. The imported region points to the
        // real file, never to a temporary audio copy. Remove only our own link.
        if dir.standardizedFileURL != folder.standardizedFileURL {
            let link=try pending ?? stage(dir)
            usleep(1000000)
            try choose(link.lastPathComponent)
            usleep(850000)
            let whereButton=try one(elements(panel).filter{desc($0)=="Where:" || stringAttr($0,"AXIdentifier")=="where popup"},"Where")
            guard stringAttr(whereButton,"AXValue")==folder.lastPathComponent else {throw BridgeError("Check import folder.")}
        }
        try choose(file.lastPathComponent)
        started=true
        for _ in 0..<90 {
            usleep(160000)
            if screenLocked() {
                throw BridgeError("The Mac locked after Open. Audio may already be imported. After unlocking, inspect the target track with logic_regions before any retry.")
            }
            guard (try? checkedStrip(r)) != nil,try headerIDs()==before,try state(automationSwitch())==false,
                  let page=try? regions(n,0,2),page["total"] as? Int==1,
                  let region=(page["regions"] as? [Object])?.first else {continue}
            reply["observed"]=region
            reply["applied"]=true
            let channels=(try inspector()["inspector_strips"] as? [Object])?.first?["format"] as? String
            reply["format"]=channels
            reply["verified"]=region["description"] as? String==file.deletingPathExtension().lastPathComponent &&
                region["start"] as? String==position && region["kind"] as? String=="Audio" &&
                channels==(r.channels==2 ? "Stereo":"Mono")
            reply["result"]="readback"
            return reply
        }
        throw BridgeError("Audio import not confirmed. Check logic_regions and dialogs before retrying. The file may already be on the track.")
    }
}
