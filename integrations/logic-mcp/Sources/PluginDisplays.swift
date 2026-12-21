import ApplicationServices
import Foundation

// Query only existing Logic plug-in editors. No activation, pressing "open",
// screenshots, menu traversal or reading from unrelated dialogs.
extension Session {
    func pluginDisplays() throws -> Object {
        var editors=[Object]()
        for w in elements(root,"AXWindows",48) where stringAttr(w,"AXSubrole")=="AXDialog" {
            let toolbar=elements(w,"AXChildren",80)
            guard toolbar.contains(where:{role($0)=="AXButton" && desc($0)=="close"}),
                  toolbar.contains(where:{role($0)=="AXCheckBox" && desc($0)=="bypass"}),
                  toolbar.contains(where:{role($0)=="AXCheckBox" && desc($0)=="compare"}),
                  toolbar.contains(where:{role($0)=="AXMenuButton" && desc($0)=="view"}) else {continue}
            var result:Object=["title":stringAttr(w,"AXTitle")]
            if let side=chainSource(toolbar) {result["side_chain"]=side}
            if let preset=toolbar.last(where:{role($0)=="AXPopUpButton"}) {
                result["setting_display"]=displayValue(preset)
            }
            var values=[Object](), panels=[String]()
            var remaining=400
            func walk(_ item:AX,_ depth:Int,_ parent:String) {
                guard depth<=7,remaining>0 else {return}
                remaining-=1
                let kind=role(item),name=label(item)
                if ["AXGroup","AXSplitGroup","AXScrollArea","AXLayoutArea","AXRadioGroup"].contains(kind) {
                    if depth==0 && !name.isEmpty {panels.append(name)}
                    for child in elements(item,"AXChildren",128) {
                        walk(child,depth+1,name.isEmpty ? parent : name)
                    }
                } else if ["AXSlider","AXCheckBox","AXPopUpButton","AXRadioButton","AXValueIndicator"].contains(kind),
                          !name.isEmpty && desc(item) != "bypass" {
                    var row:Object=["label":name,"role":kind]
                    if !parent.isEmpty {row["section"]=parent}
                    row["enabled"]=rawNumber(item,"AXEnabled")?.boolValue
                    if kind=="AXCheckBox" || kind=="AXRadioButton" {row["on"]=state(item)}
                    let display=stringAttr(item,"AXValueDescription").trimmingCharacters(in:.whitespaces)
                    if !display.isEmpty {row["display"]=display}
                    if let raw=displayValue(item) {row["raw"]=raw}
                    if kind=="AXSlider" {
                        row["min_raw"]=rawNumber(item,"AXMinValue")
                        row["max_raw"]=rawNumber(item,"AXMaxValue")
                    }
                    values.append(row)
                }
            }
            for node in toolbar where ["AXGroup","AXSplitGroup","AXScrollArea","AXLayoutArea"].contains(role(node)) {
                walk(node,0,"")
            }
            // Logic Controls view uses a table, including for hosted AU plug-ins.
            // Its first slider has units, while the adjacent control has raw steps.
            for parts in parameterRows(toolbar) where parts.count>=2 && remaining>0 {
                remaining-=1
                let field=parts[1],key=parameterName(parts[0])
                guard !key.isEmpty else {continue}
                var row:Object=["label":key,"role":role(field)]
                if role(field)=="AXGroup",let slider=elements(field).first,role(slider)=="AXSlider" {
                    row["role"]="AXSlider"
                    row["display"]=stringAttr(slider,"AXValueDescription")
                    row["raw"]=rawNumber(slider)
                    row["min_raw"]=rawNumber(slider,"AXMinValue")
                    row["max_raw"]=rawNumber(slider,"AXMaxValue")
                } else if role(field)=="AXCheckBox" {row["on"]=state(field)}
                else if role(field)=="AXPopUpButton" {row["display"]=stringAttr(field,"AXValue")}
                else if role(field)=="AXRadioGroup",let choice=elements(field).first(where:{state($0)==true}) {
                    row["display"]=label(choice)
                } else {continue}
                values.append(row)
            }
            result["panels"]=panels
            result["controls"]=values
            result["truncated"]=remaining==0
            editors.append(result)
        }
        return ["window":title,"editors":editors,"frontmost":logicProcess()?.isActive ?? false]
    }
}
