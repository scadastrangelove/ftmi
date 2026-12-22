import ApplicationServices
import Foundation

// Only read the Event pane. A project-level list has six columns and also reports "Events".
private let eventColumns = ["L","M","Position","Status","Ch","Num","Val","Length/Info"]
private let eventLimit = 4096

private func listText(_ item:AX) -> String {
    for key in ["AXValue","AXDescription","AXValueDescription"] {
        let v=stringAttr(item,key).trimmingCharacters(in:.whitespacesAndNewlines)
        if !v.isEmpty {return v}
    }
    return ""
}

private func integer(_ el:AX,_ name:String="AXValue") -> Int? {
    guard let x=rawNumber(el,name),CFGetTypeID(x) != CFBooleanGetTypeID() else {return nil}
    return Int(exactly:x.doubleValue)
}

private struct EventRow:Equatable,Codable {
    let index:Int
    let status:String
    let position:String
    let channel:Int?
    let number:Int?
    let value:Int?
    let info:String
    let note_name:String?
    let selected:Bool

    init?(_ row:AX) {
        let cells=elements(row,"AXChildren",9)
        guard cells.count==8,let i=integer(row,"AXIndex"),i>=0,
              let isSelected=rawNumber(row,"AXSelected")?.boolValue else {return nil}
        func cell(_ j:Int) -> AX? {elements(cells[j],"AXChildren",1).first}
        guard let pos=cell(2),let type=cell(3) else {return nil}
        index=i
        selected=isSelected
        status=listText(type)
        position=listText(pos)
        channel=cell(4).flatMap{integer($0)}
        let num=cell(5)
        number=num.flatMap{integer($0)}
        value=cell(6).flatMap{integer($0)}
        info=cell(7).map(listText) ?? ""
        guard !status.isEmpty,!position.isEmpty else {return nil}
        if status=="Note" {
            guard let ch=channel,(1...16).contains(ch),let pitch=number,(0...127).contains(pitch),
                  let vel=value,(1...127).contains(vel),!info.isEmpty else {return nil}
            note_name=num.map{stringAttr($0,"AXValueDescription")}
        } else {
            if status=="Control" || status=="Program" {
                guard let ch=channel,(1...16).contains(ch),let v=value,(0...127).contains(v),
                      status=="Program" || (0...127).contains(number ?? -1) else {return nil}
            }
            note_name=nil
        }
    }
}

private struct EventsView {
    let table:AX
    let scroll:AX?
    let count:Int
    let signature:String
    let filters:[String:Bool]

    init(_ s:Session,_ name:String) throws {
        let event=try one(elements(s.win).filter{role($0)=="AXRadioGroup"}.flatMap{elements($0)}.filter{
            role($0)=="AXRadioButton" && label($0)=="Event" && state($0)==true
        },"active Event tab in List Editors")
        guard role(event)=="AXRadioButton" else {throw BridgeError("Open the Event tab.")}
        let panels=elements(s.win).filter{role($0)=="AXGroup" && desc($0).isEmpty}
        let p=try one(panels.flatMap{elements($0)}.filter{role($0)=="AXGroup" && label($0)=="Event"},"Event list")
        let fields=elements(p)
        func text(_ key:String) throws -> String {
            let item=try one(fields.filter{role($0)=="AXStaticText" && label($0)==key},key)
            return stringAttr(item,"AXValue")
        }
        let path=try text("Region Path")
        guard path.utf8.elementsEqual(name.utf8) else {
            throw BridgeError("Event List must show events for the one selected region. Click its name in Tracks.")
        }
        let description=try text("Number of Items")
        let tokens=description.split(separator:" ")
        guard tokens.count==2,["Event","Events"].contains(tokens[1]),let reported=Int(tokens[0]),
              (1...eventLimit).contains(reported) else {throw BridgeError("Expected 1–4096 events in the English Event List.")}
        let areas=fields.filter{role($0)=="AXGroup" && label($0)=="Event"}.flatMap{elements($0)}.filter{role($0)=="AXScrollArea"}
        let area=try one(areas,"Event scroll area")
        let grid=try one(elements(area).filter{role($0)=="AXTable"},"event table")
        guard let header=child(grid,"AXHeader"),elements(header).map(label)==eventColumns else {
            throw BridgeError("Expected event columns L, M, Position, Status, Ch, Num, Val, Length/Info.")
        }
        var flags=[String:Bool]()
        for x in fields where role(x)=="AXCheckBox" && stringAttr(x,"AXHelp").hasPrefix("Display ") {
            flags[label(x)]=state(x)
        }
        guard flags["Notes"]==true else {throw BridgeError("Enable Notes in the Event List.")}
        var total:CFIndex=0
        guard AXUIElementGetAttributeValueCount(grid,"AXRows" as CFString,&total) == .success,
              total==reported, let sel=attr(grid,"AXSelectedRows") as? [AX] else {
            throw BridgeError("Event List count or selection unavailable.")
        }
        let ids=sel.compactMap{integer($0,"AXIndex")}
        guard ids.count==sel.count else {throw BridgeError("Event List selection unknown.")}
        filters=flags
        table=grid
        count=total
        scroll=child(area,"AXVerticalScrollBar")
        signature=try fingerprint([path,description,flags,ids.sorted()])
    }

    var fraction:Double? {scroll.flatMap{rawNumber($0)?.doubleValue}}
    func move(_ target:Double) throws {
        guard let bar=scroll,(0...1).contains(target),
              AXUIElementSetAttributeValue(bar,"AXValue" as CFString,NSNumber(value:target)) == .success else {
            throw BridgeError("Event List cannot scroll.")
        }
        usleep(35000)
    }

    // Only visible rows are trustworthy. Offscreen cells can be empty, recycled or stale.
    func page() throws -> [EventRow] {
        let refs=elements(table,"AXVisibleRows",eventLimit+1)
        let rows=refs.compactMap(EventRow.init)
        guard !rows.isEmpty,rows.allSatisfy({$0.index<count}),
              zip(rows,rows.dropFirst()).allSatisfy({$0.index+1==$1.index}) else {
            throw BridgeError("Missing or noncontiguous Event List rows. Check the columns and filters.")
        }
        return rows
    }
}

extension Session {
    func regionViewSafe() throws {
        if let toggle=try? automationSwitch() {
            guard state(toggle)==false else {throw BridgeError("Hide automation before querying regions.")}
            return
        }
        // Logic hides the switch in narrow layouts, including when List Editors is open.
        // Never walk legacy automation sublanes. Require ordinary track headers first.
        let rows=try headers()
        guard !rows.isEmpty,rows.allSatisfy({h in
            let fields=elements(h)
            return fields.contains{role($0)=="AXSlider" && label($0)=="Volume"} &&
              !fields.contains{label($0).hasPrefix("Automation ") || label($0)=="Show Region Based Automation"}
        }) else {throw BridgeError("Cannot establish a normal Tracks view. Widen Tracks and hide automation.")}
    }

    private func eventTarget(_ r:Request) throws -> (AX,Object,String) {
        try checkedStrip(r)
        try regionViewSafe()
        guard let n=r.number,let name=r.region,!name.isEmpty,name.count<179 else {throw BridgeError("Supply the exact MIDI region name.")}
        let box=try one(groups(in:panel,named:"tracks contents"),"Tracks contents")
        let lanes=elements(box,"AXChildren",2001).filter{trackNumber($0) != nil}
        guard lanes.count<=2000 else {throw BridgeError("Too many track lanes.")}
        var selected=[(Int,AX)]()
        for lane in lanes {
            guard let items=attr(lane,"AXSelectedChildren") as? [AX],let num=trackNumber(lane) else {
                throw BridgeError("Cannot verify region selection.")
            }
            selected += items.map{(num,$0)}
        }
        guard selected.count==1,selected[0].0==n,desc(selected[0].1).utf8.elementsEqual(name.utf8),
              let lane=lanes.first(where:{trackNumber($0)==n}),let total=countChildren(lane),total<=1000,
              desc(lane)==desc(try header(n)) else {throw BridgeError("Select exactly one matching MIDI region on the requested track.")}
        let items=elements(lane,"AXChildren",1001)
        guard items.count==total,let index=items.firstIndex(where:{CFEqual($0,selected[0].1)}),
              let info=(try regions(n,index,1)["regions"] as? [Object])?.first,
              info["kind"] as? String=="MIDI",info["selected"] as? Bool==true else {
            throw BridgeError("Selected MIDI region unavailable.")
        }
        return (selected[0].1,info,try fingerprint(projectIdentity()+[n,r.name ?? "",info]))
    }

    func eventList(_ r:Request) throws -> Object {
        let (_,info,identity)=try eventTarget(r)
        guard let name=r.region else {throw BridgeError("Missing region.")}
        let baseline=try EventsView(self,name)
        let token=try fingerprint([identity,baseline.signature,r.signature ?? ""])
        var result:Object=["region":info,"total":baseline.count,"filters":baseline.filters,"token":token,
                           "applied":false,"complete":false,"stable":false,"result":"visible_only"]
        var cursor=baseline.fraction
        let original=cursor
        let stop=Date().addingTimeInterval(68)

        func check() throws {
            guard Date()<stop,try eventTarget(r).2==identity else {throw BridgeError("Region changed or scan deadline exceeded.")}
            let current=try EventsView(self,name)
            guard CFEqual(current.table,baseline.table),current.signature==baseline.signature,
                  cursor==current.fraction else {throw BridgeError("Event List context, selection or scroll position changed.")}
        }
        func seek(_ f:Double) throws {
            if cursor==f {return}
            try check()
            try baseline.move(f)
            cursor=baseline.fraction
            guard let actual=cursor,abs(actual-f)<0.001 else {throw BridgeError("Scroll readback failed.")}
        }
        func scan() throws -> [EventRow] {
            if original != nil {try seek(0)}
            var rows=[EventRow]()
            var step=0.0
            while rows.count<baseline.count {
                try check()
                let page=try baseline.page()
                let end=rows.count
                guard let first=page.first,first.index<=end,end==0 || first.index<end else {
                    throw BridgeError("Missing overlap between Event List pages.")
                }
                for row in page {
                    if row.index==rows.count {rows.append(row)}
                    else if row.index>=rows.count || rows[row.index] != row {throw BridgeError("Row changed between pages.")}
                }
                guard rows.count>end else {throw BridgeError("Event List stopped advancing.")}
                if rows.count==baseline.count {break}
                if step==0 {
                    guard page.count>=5,original != nil else {throw BridgeError("Enlarge the Event List.")}
                    step=min(1,Double(page.count-4)/Double(baseline.count-page.count+2))
                }
                try seek(min(1,(cursor ?? 0)+step))
            }
            try check()
            return rows
        }
        if r.apply != true {
            let rows=try baseline.page()
            try check()
            result["events"]=try JSONSerialization.jsonObject(with:JSONEncoder().encode(rows))
            return result
        }
        guard token==r.token else {throw BridgeError("Stale Event List preview.")}
        result["applied"]=true
        do {
            let rows=try scan()
            let again=try scan()
            guard rows==again else {throw BridgeError("Event List changed between scans.")}
            result["events"]=try JSONSerialization.jsonObject(with:JSONEncoder().encode(rows))
            result["stable"]=true
            result["complete"]=true
            result["result"]="read_twice"
        } catch {
            result["detail"]=String(describing:error)
            result["result"]="incomplete"
        }
        if let f=original,cursor != f,(try? eventTarget(r).2)==identity,
           let current=try? EventsView(self,name),CFEqual(current.table,baseline.table),
           current.signature==baseline.signature,current.fraction==cursor {try? baseline.move(f)}
        result["view_restored"]=(try? EventsView(self,name)).map{view in
            view.signature==baseline.signature && view.fraction==original && CFEqual(view.table,baseline.table)
        } ?? false
        return result
    }
}
