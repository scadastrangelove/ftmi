import Foundation

struct Request: Decodable {
    let action:String
    var number:Int?
    var name:String?
    var offset:Int?
    var limit:Int?
    var window:String?
    var control:String?
    var enabled:Bool?
    var apply:Bool?
    var allow_editor:Bool?
    var side_chain:String?
    var inspector_name:String?
    var plugin:String?
    var kind:String?
    var menu:[String]?
    var path:String?
    var points:[FaderPoint]?
    var lane:[LanePoint]?
    var signature:String?
    var indices:[Int]?
    var region:String?
    var value:Int?
    var token:String?
    var frequency_hz:Double?
    var q:Double?
    var threshold_db:Double?
    var output_gain_db:Double?
    var mix_percent:Double?
    var ratio:Double?
    var attack_ms:Double?
    var release_ms:Double?
    var auto_release:Bool?
    var detector:String?
    var insert_index:Int?
    var target:String?
    var curve:[PluginPoint]?
    var destination:String?
    var save_current:Bool?
    var stamp:String?
    var channels:Int?
    var frames:Int?
    var rate:Int?
    var depth:Int?
}

func perform(_ r:Request) throws -> Object {
    if r.action=="status" {return status()}
    if r.action=="installation" {return installation()}
    if r.action=="probe_unit" {return try probeUnit(r)}
    let offset=r.offset ?? 0, limit=r.limit ?? 50
    guard (0...100000).contains(offset), (1...100).contains(limit),
          (1...100000).contains(r.number ?? 1) else {throw BridgeError("Invalid range.")}
    let s=try Session()
    switch r.action {
    case "plugin_controls","plugin_automation","strip_edit":return try s.mixOperation(r)
    case "alternative","track_edit","bounce","import_audio":return try s.projectOperation(r)
    case "insert_plugin":return try s.insertPlugin(r)
    case "repeat_region":return try s.repeatRegion(r)
    case "create_track":return try s.createTrack(r)
    case "ride":return try s.ride(r)
    case "automation_lane":return try s.automationLane(r)
    case "event_list":return try s.eventList(r)
    case "mackie_context":
        try s.validateProject(r.window ?? "")
        guard let play=s.transport("play"),state(play)==false,
              !elements(s.root,"AXWindows",48).contains(where:{stringAttr($0,"AXSubrole")=="AXDialog"}) else {
            throw BridgeError("Stop playback and close dialogs before MCU commands.")
        }
        let headers=try s.headers()
        guard (1...256).contains(headers.count) else {throw BridgeError("Expected 1–256 visible tracks.")}
        var stateInfo:Object=["identity":try fingerprint(s.projectIdentity()),"tracks":headers.map{s.trackInfo($0)}]
        let group=try one(groups(in:s.panel,named:"tracks header"),"tracks header")
        stateInfo["selected"]=elements(group,"AXSelectedChildren",257).compactMap(trackNumber)
        if r.enabled==true {
            let ins=try s.inspector()
            guard let strip=(ins["inspector_strips"] as? [Object])?.first else {
                throw BridgeError("Show the selected channel in the Inspector.")
            }
            stateInfo["channel"]=strip["name"]
            stateInfo["inserts"]=strip["inserts"]
        }
        return stateInfo
    case "import_midi":return try s.importMIDI(r)
    case "piano","notes","select_notes","note_control":return try s.piano(r)
    case "library":return try s.library(r)
    case "inventory_select":return try s.inventorySelect(r)
    case "pad_editor":return try s.padEditor(r)
    case "session":return try s.summary()
    case "tracks":return try s.tracks(offset,limit)
    case "regions":
        guard let n=r.number else {throw BridgeError("Missing track number.")}
        return try s.regions(n,offset,limit)
    case "inspector":return try s.inspector()
    case "compressor":return try s.compressor(r)
    case "plugin_displays":return try s.pluginDisplays()
    case "set_switch":return try s.setSwitch(r)
    case "fullscreen":return try s.fullscreen(r)
    default:throw BridgeError("Unknown action.")
    }
}
do {
    let raw=FileHandle.standardInput.readDataToEndOfFile()
    guard raw.count<8192 else {throw BridgeError("Oversize request.")}
    let request=try JSONDecoder().decode(Request.self,from:raw)
    let obj=try perform(request)
    let encoded=try JSONSerialization.data(withJSONObject:obj,options:[.sortedKeys,.withoutEscapingSlashes])
    FileHandle.standardOutput.write(encoded)
    print("")
} catch {
    let err=(try? JSONSerialization.data(withJSONObject:["error":String(describing:error)])) ?? Data()
    FileHandle.standardOutput.write(err)
    print("")
    exit(1)
}
