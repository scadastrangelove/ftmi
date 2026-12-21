import ApplicationServices
import CryptoKit
import Foundation

private func caption(_ item: AX) -> String {
    let name=label(item)
    return name.isEmpty ? stringAttr(item,"AXValue") : name
}

private func descendants(_ node: AX, depth: Int=10) -> [AX] {
    guard depth>0 else {return []}
    var result=[AX]()
    for x in elements(node,"AXChildren",48) {
        result.append(x)
        if ["AXGroup","AXUnknown","AXSplitGroup","AXScrollArea","AXBrowser","AXRadioGroup"].contains(role(x)),
           desc(x) != "Piano Roll keyboard" {
            result += descendants(x,depth:depth-1)
        }
    }
    return result
}

private func selection(_ area: AX, _ notes: [AX]) -> [Int] {
    let list=elements(area,"AXSelectedChildren",notes.count+1)
    return notes.enumerated().compactMap { i,node in
        list.contains(where:{CFEqual($0,node)}) ? i+1 : nil
    }
}

private func setValue(_ el: AX, _ key: String, _ value: CFTypeRef) throws {
    var writable: DarwinBoolean=false
    guard AXUIElementIsAttributeSettable(el,key as CFString,&writable) == .success,writable.boolValue,
          AXUIElementSetAttributeValue(el,key as CFString,value) == .success
    else {throw BridgeError("Logic rejected \(key). Inspect the current selection before continuing.")}
}

extension Session {
    func checkedStrip(_ r: Request) throws {
        guard let expected=r.window, let n=r.number, let name=r.name else {throw BridgeError("Missing target.")}
        try validateProject(expected)
        guard let play=transport("play"),state(play)==false,
              try trackInfo(header(n))["name"] as? String==name,
              try inspector()["selected_track_numbers"] as? [Int]==[n],
              !elements(root,"AXWindows",48).contains(where:{stringAttr($0,"AXSubrole")=="AXDialog"})
        else {throw BridgeError("Check transport, selected track, name and dialogs.")}
    }

    func piano(_ r: Request) throws -> Object {
        let panel=try one(elements(win).filter{role($0)=="AXGroup" && desc($0)=="Piano Roll"},"visible Piano Roll")
        let nodes=descendants(panel)
        let area=try one(nodes.filter{role($0)=="AXLayoutArea" && desc($0)=="Piano Roll"},"Piano Roll notes")
        let count=countChildren(area) ?? 0
        guard count<=8192 else {throw BridgeError("Choose a shorter MIDI region (8192 note limit).")}
        let notes=elements(area,"AXChildren",max(1,count))
        guard notes.count==count else {throw BridgeError("Incomplete Piano Roll. Refresh the selection.")}
        let selected=selection(area,notes)
        let legend=nodes.first{desc($0)=="Piano Roll legend"}.map{elements($0).map{caption($0)}} ?? []
        let trackNumbers=(try? inspector()["selected_track_numbers"] as? [Int]) ?? []
        var sliders=Object()
        for item in nodes where role(item)=="AXSlider" && ["Strength","Swing","Velocity"].contains(desc(item)) {
            sliders[desc(item)]=rawNumber(item)
        }
        let grids=nodes.filter{role($0)=="AXMenuButton" && desc($0).isEmpty==false && !desc($0).contains("Tool")}
        var result:Object=["window":title,"legend":legend,"count":count,"selected":selected,"sliders":sliders,
                           "track_numbers":trackNumbers,"menus":grids.map{caption($0)}]
        let controls=nodes.filter{role($0)=="AXGroup" && elements($0).contains(where:{caption($0).hasPrefix("Time Quantize")})}
        if let box=controls.first {
            let timeFields=descendants(box)
            result["grid"]=timeFields.first{role($0)=="AXMenuButton"}.map{caption($0)}
            result["time_quantize"]=timeFields.contains(where:{role($0)=="AXButton" && caption($0)=="Q"})
        }
        if let x=nodes.first(where:{desc($0)=="MIDI Out"}) {result["midi_out"]=state(x)}
        result["velocity_note"]="Velocity is the Inspector display. It can remain unchanged across different selections. Use a matching MIDI file for individual velocities."
        if r.action=="piano" {return result}
        if r.action=="notes" {
            let offset=r.offset ?? 0, limit=r.limit ?? 50
            var data=[Object]()
            for i in offset..<max(offset,min(offset+limit,count)) {
                let item=notes[i]
                let text=desc(item)
                let parts=text.components(separatedBy:", ")
                data.append(["index":i+1,"selected":selected.contains(i+1),"description":text,
                    "position":String((parts.first ?? "").dropFirst(8)).trimmingCharacters(in:.whitespaces),
                    "pitch":parts.last ?? "","duration":stringAttr(item,"AXSizeDescription").trimmingCharacters(in:.whitespaces)])
            }
            result["notes"]=data
            result["offset"]=offset
            return result
        }
        try checkedStrip(r)
        guard let n=r.number,let region=r.region,let wanted=r.indices,
              legend.contains(region) || legend.contains("in "+region),
              selected.count<=128, wanted.allSatisfy({$0>0 && $0<=count}),Set(wanted).count==wanted.count,
              let regions=try regions(n,0,100)["regions"] as? [Object],
              regions.filter({$0["selected"] as? Bool==true}).count==1,
              regions.contains(where:{$0["description"] as? String==region && $0["kind"] as? String=="MIDI" && $0["selected"] as? Bool==true})
        else {throw BridgeError("Choose exactly one matching MIDI region and valid note indices.")}
        let changing=r.action=="select_notes"
        if !changing && (selected.isEmpty || selected != wanted.sorted()) {
            throw BridgeError("Choose the exact note set first. A global edit is unavailable.")
        }
        let ids=Set(selected+wanted).sorted()
        let fingerprint=ids.map{"\($0) "+desc(notes[$0-1])+" "+stringAttr(notes[$0-1],"AXSizeDescription")}
        let context: [Any]=[title,logicProcess()?.processIdentifier ?? 0,n,r.name ?? "",region,count,selected,
                            fingerprint,sliders,r.action,r.control ?? "",r.value ?? -1,wanted,result["grid"] ?? ""]
        let bytes=try JSONSerialization.data(withJSONObject:context,options:.sortedKeys)
        let token=SHA256.hash(data:bytes).map{String(format:"%02x",$0)}.joined()
        result["token"]=token
        result["requested"]=wanted
        result["backend"]="accessibility"
        result["verified"]=false
        result["applied"]=false
        result["targets"]=Array(fingerprint.prefix(16))
        if r.apply != true {result["result"]="preview";return result}
        guard r.token==token else {throw BridgeError("Selection or settings changed. Preview the edit again.")}
        try checkedStrip(r)
        guard selection(area,notes)==selected else {throw BridgeError("Selected notes changed.")}
        if changing {
            for i in ids where selected.contains(i) != wanted.contains(i) {
                try setValue(notes[i-1],"AXSelected",NSNumber(value:wanted.contains(i)))
            }
            usleep(65000)
            let after=selection(area,notes)
            result["observed"]=after
            result["verified"]=after==wanted.sorted()
        } else if let key=r.control,["Strength","Swing","Velocity"].contains(key),let value=r.value,
                  (key=="Velocity" ? 1...127 : 0...100).contains(value) {
            let slider=try one(nodes.filter{role($0)=="AXSlider" && desc($0)==key},key)
            if key=="Velocity" || rawNumber(slider)?.intValue != value {
                try setValue(slider,"AXValue",NSNumber(value:value))
                usleep(80000)
            }
            result["observed"]=rawNumber(slider)
            let matches=rawNumber(slider)?.intValue==value
            result["slider_matches"]=matches
            result["verified"]=matches && key != "Velocity"
            result["readback"]="slider only"
        } else if r.control=="quantize",let box=controls.first {
            let button=try one(descendants(box).filter{role($0)=="AXButton" && caption($0)=="Q"},"Time Quantize Q")
            guard canPress(button), AXUIElementPerformAction(button,"AXPress" as CFString) == .success else {
                throw BridgeError("Cannot confirm Q. Inspect notes before retrying.")
            }
            usleep(120000)
            result["observed"]=Array(elements(area,"AXSelectedChildren",16).map{desc($0)})
            result["readback"]="Q was pressed. Compare resulting note positions separately."
        } else {throw BridgeError("Unknown note control.")}
        result["applied"]=true
        return result
    }

    func library(_ r:Request) throws -> Object {
        let panel=try one(elements(win).filter{desc($0)=="Library"},"open Library")
        let nodes=descendants(panel)
        let lists=nodes.filter{role($0)=="AXList"}
        let columns=lists.enumerated().map { i,list -> Object in
            let rows=elements(list,"AXChildren",2048)
            return ["column":i+1,"count":countChildren(list) ?? rows.count,"items":rows.map{caption($0)},
                    "selected":elements(list,"AXSelectedChildren",10).map{caption($0)}]
        }
        let current=(try? inspector()["library_display"] as? String) ?? ""
        var result:Object=["window":title,"current":current,"columns":columns,"applied":false]
        guard let index=r.offset,let target=r.plugin else {return result}
        try checkedStrip(r)
        guard index>=1 && index<=lists.count else {throw BridgeError("Check the Library column.")}
        let list=lists[index-1]
        let row=try one(elements(list,"AXChildren",2048).filter{caption($0)==target},"exact Library item")
        let bytes=try JSONSerialization.data(withJSONObject:[title,logicProcess()?.processIdentifier ?? 0,current,columns,index,target,r.name ?? "",r.number ?? -1] as [Any],options:.sortedKeys)
        let token=SHA256.hash(data:bytes).map{String(format:"%02x",$0)}.joined()
        result["token"]=token
        result["requested"]=target
        result["verified"]=false
        result["warning"]="Loading a patch can replace the full channel strip, routing and track name."
        guard r.apply==true else {result["result"]="preview";return result}
        guard token==r.token else {throw BridgeError("Library changed. Preview again.")}
        try checkedStrip(r)
        if !elements(list,"AXSelectedChildren",10).contains(where:{CFEqual($0,row)}) {
            guard AXUIElementPerformAction(row,"AXPress" as CFString) == .success else {
                throw BridgeError("Unconfirmed Library action. Inspect Logic before retrying.")
            }
            result["applied"]=true
            usleep(430000)
        }
        result["observed"]=elements(list,"AXSelectedChildren",10).map{caption($0)}
        result["verified"]=(result["observed"] as? [String])==[target]
        result["readback"]="Library row selection only. Inspect the strip before auditioning."
        return result
    }
}
