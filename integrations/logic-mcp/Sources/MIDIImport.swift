import AppKit
import ApplicationServices
import CryptoKit
import Foundation

private func box(_ el:AX) throws -> CGRect {
    var p=CGPoint.zero
    var sz=CGSize.zero
    guard let a=attr(el,"AXPosition"),CFGetTypeID(a)==AXValueGetTypeID(),
          let b=attr(el,"AXSize"),CFGetTypeID(b)==AXValueGetTypeID(),
          AXValueGetValue(a as! AXValue,.cgPoint,&p),AXValueGetValue(b as! AXValue,.cgSize,&sz),
          sz.width>0,sz.height>0 else {throw BridgeError("Missing or hidden Logic element.")}
    return CGRect(origin:p,size:sz)
}

private final class FileSource:NSView,NSDraggingSource {
    var item:NSDraggingItem?
    var started=false
    var ended=false
    var copied=false
    override func acceptsFirstMouse(for event:NSEvent?)->Bool {true}
    override func mouseDown(with event:NSEvent) {}
    override func mouseDragged(with event:NSEvent) {
        guard !started,let file=item else {return}
        started=true
        let drag=beginDraggingSession(with:[file],event:event,source:self)
        drag.animatesToStartingPositionsOnCancelOrFail=false
    }
    func draggingSession(_ s:NSDraggingSession,sourceOperationMaskFor ctx:NSDraggingContext)->NSDragOperation {.copy}
    func ignoreModifierKeys(for session:NSDraggingSession)->Bool {true}
    func draggingSession(_ s:NSDraggingSession,endedAt point:NSPoint,operation:NSDragOperation) {
        copied=operation.contains(.copy)
        ended=true
    }
}

private struct DropTarget {
    let point:CGPoint
    let row:AX
    let pid:pid_t
    let session:Session
    let request:Request
    let tick:Int
    func valid()->Bool {
        var hit:AX?
        var owner:pid_t=0
        guard AXUIElementCopyElementAtPosition(AXUIElementCreateSystemWide(),Float(point.x),Float(point.y),&hit) == .success,
              let el=hit,AXUIElementGetPid(el,&owner) == .success,owner==pid,CFEqual(el,row),
              countChildren(row)==0,(try? session.nativeFocus(request)) != nil,
              (try? LogicPosition(session).tick())==tick else {return false}
        return true
    }

    // Only the specific new tempo dialog for this drop may be answered.
    func declineTempo() {
        for _ in 0..<45 {
            usleep(65000)
            guard rawNumber(session.root,"AXFrontmost")?.boolValue==true,
                  let w=child(session.root,"AXMainWindow"),CFEqual(w,session.win) else {return}
            let dialogs=elements(session.root,"AXWindows").filter{stringAttr($0,"AXSubrole")=="AXDialog"}
            if dialogs.isEmpty {
                if (countChildren(row) ?? 0)>0 {return}
                continue
            }
            guard dialogs.count==1 else {return}
            let fields=elements(dialogs[0])
            let choices=fields.filter{role($0)=="AXButton"}
            guard fields.contains(where:{role($0)=="AXStaticText" && (stringAttr($0,"AXValue")=="Also import tempo information?" || label($0)=="Also import tempo information?")}),
                  choices.map(label).sorted()==["Cancel","Import Tempo","No"],
                  fields.filter({role($0)=="AXCheckBox"}).allSatisfy({state($0)==false}),
                  let no=choices.first(where:{label($0)=="No"}),canPress(no) else {return}
            try? action(no)
            return
        }
    }

    func transfer(_ file:URL) throws -> Bool {
        guard let screen=NSScreen.screens.first,let previous=CGEvent(source:nil)?.location else {
            throw BridgeError("A local screen and pointer are required.")
        }
        let source=CGPoint(x:point.x-64,y:point.y)
        let cocoa=CGPoint(x:source.x,y:screen.frame.maxY-source.y)
        let frame=NSRect(x:cocoa.x-8,y:cocoa.y-8,width:16,height:16)
        guard NSScreen.screens.contains(where:{$0.visibleFrame.contains(frame)}),valid() else {
            throw BridgeError("Show the empty lane under the playhead. Remove overlays and refresh.")
        }
        let app=NSApplication.shared
        app.setActivationPolicy(.accessory)
        app.finishLaunching()
        let panel=NSPanel(contentRect:frame,styleMask:[.borderless,.nonactivatingPanel],backing:.buffered,defer:false)
        let view=FileSource(frame:NSRect(x:0,y:0,width:16,height:16))
        panel.contentView=view
        panel.level = .floating
        panel.orderFrontRegardless()
        panel.display()
        defer {panel.orderOut(nil)}
        RunLoop.current.run(until:Date().addingTimeInterval(0.10))
        let item=NSDraggingItem(pasteboardWriter:file as NSURL)
        item.setDraggingFrame(NSRect(x:2,y:2,width:12,height:12),contents:NSImage(size:NSSize(width:12,height:12)))
        view.item=item

        // Mouse down must hit our own temporary panel. Never press a Logic control.
        let path=(1...11).map{CGPoint(x:source.x+64*Double($0)/11,y:point.y)}
        let moves=path.compactMap{CGEvent(mouseEventSource:nil,mouseType:.leftMouseDragged,mouseCursorPosition:$0,mouseButton:.left)}
        guard moves.count==path.count,
              let down=CGEvent(mouseEventSource:nil,mouseType:.leftMouseDown,mouseCursorPosition:source,mouseButton:.left),
              let up=CGEvent(mouseEventSource:nil,mouseType:.leftMouseUp,mouseCursorPosition:point,mouseButton:.left),
              let cancel=CGEvent(mouseEventSource:nil,mouseType:.leftMouseUp,mouseCursorPosition:source,mouseButton:.left),
              valid(),NSEvent.pressedMouseButtons==0,NSEvent.modifierFlags.intersection([.command,.option,.control,.shift]).isEmpty,
              NSWindow.windowNumber(at:cocoa,belowWindowWithWindowNumber:0)==panel.windowNumber else {
            throw BridgeError("Pointer busy, modifiers pressed or transfer panel obscured.")
        }
        // AppKit runs a nested tracking loop during a file drag. Keep mouse-up independent.
        let completed=DispatchSemaphore(value:0)
        let began=ProcessInfo.processInfo.systemUptime
        func quiet()->Bool {
            let elapsed=ProcessInfo.processInfo.systemUptime-began
            return [CGEventType.keyDown,.rightMouseDown,.otherMouseDown,.scrollWheel,.mouseMoved].allSatisfy{
                CGEventSource.secondsSinceLastEventType(.combinedSessionState,eventType:$0)>=elapsed
            }
        }
        down.post(tap:.cghidEventTap)
        DispatchQueue.global().async {
            defer {completed.signal()}
            for event in moves {
                usleep(60000)
                guard quiet() else {cancel.post(tap:.cghidEventTap);return}
                event.post(tap:.cghidEventTap)
            }
            usleep(580000)
            guard quiet(),valid() else {cancel.post(tap:.cghidEventTap);return}
            up.post(tap:.cghidEventTap)
            declineTempo()
        }
        let stop=Date().addingTimeInterval(6)
        while !view.ended && Date()<stop {
            if let e=app.nextEvent(matching:.any,until:Date().addingTimeInterval(0.015),inMode:.default,dequeue:true){app.sendEvent(e)}
        }
        _=completed.wait(timeout:.now()+5)
        if let now=CGEvent(source:nil)?.location,abs(now.x-point.x)<2,abs(now.y-point.y)<2 {
            CGWarpMouseCursorPosition(previous)
        }
        return view.copied
    }
}

extension Session {
    private func importPlan(_ r:Request) throws -> (Object,DropTarget) {
        try checkedStrip(r)
        guard let pid=logicProcess()?.processIdentifier,let n=r.number,let sig=r.signature,sig.count==64,
              let name=r.region,!name.isEmpty,state(try automationSwitch())==false,
              let instrument=try insertSlot("instrument").1,!instrument.isEmpty else {
            throw BridgeError("Select a software instrument with a loaded patch and hide automation.")
        }
        let group=try one(groups(in:panel,named:"tracks contents"),"Tracks contents")
        let row=try one(elements(group,"AXChildren",2001).filter{trackNumber($0)==n},"destination track")
        guard role(row)=="AXLayoutArea",desc(row)==desc(try header(n)),countChildren(row)==0 else {
            throw BridgeError("The destination must be one empty instrument lane.")
        }
        let ruler=try LogicPosition(self)
        let tick=try ruler.tick()
        let thumb=try box(ruler.thumb)
        let lane=try box(row)
        let point=CGPoint(x:thumb.midX,y:lane.midY)
        guard try box(win).contains(point),try box(group).contains(point),point.y>thumb.maxY,lane.height>=12 else {
            throw BridgeError("Scroll the target lane and playhead into view.")
        }
        let token=try fingerprint(projectIdentity()+[n,r.name ?? "",instrument,sig,name,tick,try headerIDs()])
        let plan:Object=["token":token,"instrument":instrument,"tick":tick,"position":ruler.display,"ppq":960,
            "applied":false,"verified":false,"result":"preview",
            "warning":"Foreground file drop at the playhead. Logic snap settings can shift the region. Keep the pointer idle. Any tempo prompt is answered No."]
        return (plan,DropTarget(point:point,row:row,pid:pid,session:self,request:r,tick:tick))
    }

    func importMIDI(_ r:Request) throws -> Object {
        var reply=try importPlan(r).0
        if r.apply != true {return reply}
        guard let n=r.number,let token=r.token,reply["token"] as? String==token,menuFrames().isEmpty,
              let path=r.path,let fileName=r.region,URL(fileURLWithPath:path).lastPathComponent==fileName+".mid",
              let data=try? Data(contentsOf:URL(fileURLWithPath:path)),data.count<=16777216,
              data.starts(with:[0x4d,0x54,0x68,0x64]),SHA256.hash(data:data).map({String(format:"%02x",$0)}).joined()==r.signature else {
            throw BridgeError("Stale target or changed MIDI data. Preview again.")
        }
        let input=try InputGuard()
        let old=try focusForMenu(r)
        defer {restoreFocus(old)}
        let (fresh,target)=try importPlan(r)
        guard fresh["token"] as? String==token else {throw BridgeError("Destination changed.")}
        let before=try headerIDs()
        let tempo=try summary()["tempo_display"] as? NSNumber
        try input.check()
        reply["copy_reported"]=try target.transfer(URL(fileURLWithPath:path))
        reply["result"]="check_logic_before_retry"
        for _ in 0..<22 {
            usleep(90000)
            guard let s=try? Session(),s.title==title,CFEqual(s.win,win),(try? s.checkedStrip(r)) != nil,
                  (try? s.headerIDs())==before else {break}
            guard let page=try? s.regions(n,0,2),page["total"] as? Int==1,
                  let item=(page["regions"] as? [Object])?.first else {continue}
            reply["applied"]=true
            reply["observed"]=item
            let sameTempo=(try s.summary()["tempo_display"] as? NSNumber)==tempo
            reply["tempo_display_unchanged"]=sameTempo
            let onGrid=item["start"] as? String==fresh["position"] as? String
            let identified=item["description"] as? String==fileName
            reply["at_playhead"]=onGrid
            reply["name_matches"]=identified
            if onGrid && identified && sameTempo && item["kind"] as? String=="MIDI" {
                reply["verified"]=true
                reply["result"]="midi_region_at_playhead"
            } else {reply["result"]="inspect_imported_region"}
            break
        }
        return reply
    }
}
