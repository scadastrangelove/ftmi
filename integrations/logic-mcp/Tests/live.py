"""MCP stdio integration. Read Logic, dry-run controls. Does not send MIDI, toggle anything or change a project."""
import asyncio
import sys
import tempfile
import mido
from pathlib import Path
import json
import os
from mcp.client.stdio import stdio_client, StdioServerParameters
from mcp import ClientSession

ROOT = Path(__file__).resolve().parents[1]

async def main():
    async with stdio_client(StdioServerParameters(command=str(ROOT/"run.sh"), cwd="/", env={**os.environ})) as pipes:
        async with ClientSession(*pipes) as session:
            await session.initialize()
            tools = (await session.list_tools()).tools
            names={t.name for t in tools}
            print("tools", len(names), sorted(names))
            bridge = {"logic_key_commands", "logic_bridge", "logic_key_command", "logic_dialog", "logic_dialog_answer"}
            assert names & bridge == (bridge if os.environ.get("FTMI_LOGIC_BRIDGE") == "1" else set()), "the bridge tools come with the flag only"
            assert names - bridge == {"logic_"+s for s in ("status","session","project","tracks","regions",
                    "remote","remote_state","remote_command","remote_answer","remote_notes","remote_undo","remote_pattern","remote_operation","remote_measure","remote_snapshot","remote_plugin_inventory","remote_plugin_set","remote_plugin_insert","remote_plugin_preset","remote_routing","remote_sends","remote_faders","remote_stack","command_inventory","command_guide",
                    "inspector","track_switch","transport","macro","midi_port","fullscreen","plugin_displays","compressor",
                    "inventory","inventory_walk","inventory_report","unit_probe","pad","pad_navigate",
                    "mixer","channel","eq","plugin_parameters","instrument_parameters","meters",
                    "set_controls","parameter_scan","piano_roll","notes","select_notes","quantize",
                    "humanize","edit_notes","audition","capture_audio","preset_browser",
                    "create_track","insert_plugin","create_region","repeat_region","mix_snapshot","fader_ride","parameter_ride",
                    "alternative","track_edit","plugin_controls","plugin_automation","strip_edit","bounce","import_audio",
                    "automation_lane","import_midi","mackie","mackie_switch","mackie_mix","mackie_view","mackie_parameters","mackie_turn","sampler_inventory","render_offline","match_instrument","event_list","verify_region","rank_sounds","choose_sound","macro_ride","control_snapshot")}
            async def call(tool, expect_err=False, **args):
                result=await session.call_tool("logic_"+tool, args)
                assert result.isError == expect_err, (tool,result.content[0].text[:200])
                if not expect_err:
                    return result.structuredContent or json.loads(result.content[0].text)
            if sys.argv[1:] == ["--offline"]:
                with tempfile.TemporaryDirectory() as folder:
                    path = Path(folder) / "two notes.mid"
                    data = mido.MidiFile(ticks_per_beat=480)
                    track = data.add_track()
                    for pitch in (60, 67):
                        track.append(mido.Message("note_on", note=pitch, time=17))
                        track.append(mido.Message("note_off", note=pitch, time=103))
                    data.save(path)
                    target = dict(window="Test - Tracks", number=1, name="Piano")
                    schema = next(t.inputSchema for t in tools if t.name=="logic_insert_plugin")
                    assert "inspector_name" in schema["properties"]
                    assert "inspector_name" not in schema["required"]
                    assert "target" in schema["properties"]
                    await call("insert_plugin", True, strip=target, kind="effect", target="output")
                    await call("alternative", True, window=target["window"], operation="switch", name="Test")
                    await call("plugin_controls", True, strip=target, plugin="Test", settings={"x": {} })
                    await call("strip_edit", True, strip=target, operation="volume_raw", volume_raw=234)
                    for pts in ([], [{"tick":1,"value":2},{"tick":2}], [{"tick":10},{"tick":10}], [{"tick":0,"value":True}]):
                        await call("plugin_automation", True, strip=target, plugin="EQ", slot=1, parameter="Cut", points=pts)
                    await call("import_audio", True, strip=target, path=str(path), tick=0)
                    await call("bounce", True, strip=target, path=str(path), frames=10)
                    await call("insert_plugin", True, strip=target, kind="instrument", inspector_name="Inst 1")
                    await call("insert_plugin", True, strip=target, kind="effect", inspector_name="")
                    for args in ({"output_gain_db":-13},{"output_gain_db":13},{"mix_percent":-1},{"mix_percent":101}):
                        await call("compressor", True, **target, side_chain="Internal", **args)
                    await call("import_midi", True, strip=target, path=str(path), apply=True)
                    for points in ([], [dict(tick=0)], [dict(tick=2),dict(tick=1)],
                                   [dict(tick=0,value=127),dict(tick=1)], [dict(tick=-1)],
                                   [dict(tick=0,value=234)]):
                        await call("automation_lane", True, strip=target, points=points, apply=True)
                    before = path.read_bytes()
                    source = dict(path=str(path), track=0)
                    assert not (await call("mackie", action="open"))["open"]
                    assert not (await call("mackie"))["open"]
                    for tool, invalid in [
                        ("mackie_mix", dict(control="pan",slot=9,value=0)),
                        ("mackie_mix", dict(control="volume_db",slot=1,value=7)),
                        ("mackie_view", dict(action="record")),
                        ("mackie_turn", dict(slot=1,steps=16,page_signature="a"*64)),
                        ("mackie_parameters", dict(pages=13)),
                    ]:
                        await call(tool, True, strip=target, **invalid)
                    found = await call("sampler_inventory", query="gm:33")
                    if found["total"]:
                        plan = await call("render_offline", clip=source, preset="gm:33")
                        assert not plan["applied"] and plan["passage"]["notes"] == 2
                        await call("render_offline", True, clip=source, preset="gm:33", apply=True)
                    info = await call("notes", **source)
                    assert info["count"] == 2 and info["ppq"] == 480
                    for name, args in (
                        ("humanize", dict(feel="guitar", seed=42)),
                        ("quantize", dict(division=16, strength=80)),
                        ("edit_notes", dict(edits=[dict(index=1, velocity=93)])),
                    ):
                        preview = await call(name, source=source, **args)
                        assert preview["changed"] and not preview["applied"]
                        assert preview["signature"] == info["signature"]
                        await call(name, True, source=source, apply=True, **args)
                    assert path.read_bytes() == before and list(path.parent.iterdir()) == [path]
                print("Offline stdio discovery and MIDI previews OK")
                return
            status=await call("status")
            print(status)
            assert status["accessibility"] and status["logicRunning"]
            snap=await call("session")
            live=snap["live"]
            title=live["window"]
            report=await call("inventory")
            assert report["project"]["window"]==title and report["installation"]["profile"]["supported"]==171
            assert not (await call("pad"))["open"]
            assert (await call("pad",action="open"))["result"]=="preview"
            assert (await call("inventory_report",action="live"))["result"]=="preview"
            await call("inventory",True,limit=101)
            await call("set_controls",True,window=title,edits=[dict(handle="invalid",value=.5)])
            print("Inventory",report["counts"])
            snapshot=await call("plugin_displays")
            assert snapshot["window"]==title and isinstance(snapshot["editors"],list)
            print("existing plug-in editors",len(snapshot["editors"]))
            print("title",title,"tracks",live['track_count'],"position",live['position'])
            if live.get("project_path"):
                saved=await call("project")
                assert saved["project"]==snap["saved"]["project"]
                print("saved:", saved['alternative_name'],saved['bpm'], saved['track_count'])
            items=(await call("tracks",limit=100))["tracks"]
            print("headers",len(items))
            assert items
            track=next(t for t in items if type(t.get("mute")) is bool and t.get("name"))
            regs=await call("regions",number=track['number'],limit=2)
            print("regions",regs['total'],[r.get("kind") for r in regs["regions"]])
            if track.get("expanded") is False:
                assert regs["total"] is None and not regs["regions"] and "note" in regs
                assert snap.get("same_track_count") is None
            if "Inspector" not in title:
                ins=await session.call_tool("logic_inspector",{})
                if not ins.isError:
                    print("inspector inserts", [len(strip['inserts']) for strip in ins.structuredContent['inspector_strips']])
                else: print("inspector hidden")
            if live.get("recording") is False:
                if "fullscreen" in live:
                    check=await call("fullscreen",window=title,enabled=live["fullscreen"])
                    assert not check["applied"] and check["result"]=="already_set"
                stack=next((t for t in items if "expanded" in t),None)
                if stack:
                    check=await call("track_switch",window=title,number=stack["number"],name=stack["name"],
                                     control="expanded",enabled=not stack["expanded"])
                    assert not check["applied"] and check["result"]=="preview"
                spec=dict(window=title,number=track["number"],name=track["name"],
                          control="mute",enabled=not track['mute'])
                preview=await call("track_switch",**spec)
                assert not preview["applied"] and preview["result"]=="preview"
                print("switch preview",preview["result"])
                await call("track_switch",True,**{**spec,"name":"intentionally incorrect track for dry run"})
                await call("transport",True,window=title+"X",control="play",enabled=True)
                preview=await call("transport",window=title,control="cycle",enabled=not live["cycle"])
                assert not preview["applied"]
                port=await call("midi_port")
                assert not port["open"]
                preview=await call("macro",slot=3,value=79,window=title)
                assert not preview["sent"] and preview["cc"]==82
                print("CC dry run",preview)
            await call("macro",True,slot=5,value=3,window=title)
            await call("transport",True,control="record",enabled=True,window=title)
            await call("compressor",True,window=title+"X",number=1,name="no match",side_chain="Internal")
            await call("compressor",True,window=title,number=1,name="test",side_chain="Internal",ratio=20)
            await call("tracks",True,limit=101)
            await call("project",True,path="/")
            print("PASS")
if __name__=="__main__":
    asyncio.run(main())
