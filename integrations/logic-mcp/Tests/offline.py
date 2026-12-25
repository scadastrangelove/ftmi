"""Offline checks. No access to live DAW, user's projects or MIDI clients."""
import plistlib
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import project
import midi
import server


class MetadataTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)/"Example.logicx"
        (self.root/"Resources").mkdir(parents=True)
        self.desc = self.root/"Resources/ProjectInformation.plist"
        self.desc.write_bytes(plistlib.dumps({"ActiveVariant":1, "VariantNames":{"0":"Base","1":"Demo"}}))
        for i in [0,1]:
            folder=self.root/"Alternatives"/f"{i:03}"
            folder.mkdir(parents=True)
            data={"NumberOfTracks":i+1, "BeatsPerMinute":83+i, "AudioFiles":["Audio Files/A.wav"]}
            (folder/"MetaData.plist").write_bytes(plistlib.dumps(data,fmt=plistlib.FMT_BINARY))
        self.path=str(self.root)

    def test_select_and_distinguish_states(self):
        live={"window":"Project", "track_count":5,"project_path":self.path}
        merged=project.attach_saved(live)
        self.assertEqual(merged["saved"]["bpm"],84)
        self.assertEqual(merged["live"]["track_count"],5)
        self.assertFalse(merged["same_track_count"])
        self.assertIsNone(project.attach_saved({**live,"collapsed_stacks":[1]})["same_track_count"])
        self.assertEqual(project.metadata(self.path,0,True)["audio_files"],["A.wav"])
        self.assertNotIn("audio_files", merged["saved"])

    def test_missing_and_ambiguous_alternatives(self):
        with self.assertRaises(ValueError): project.metadata(self.path,9)
        self.desc.write_bytes(plistlib.dumps({}))
        with self.assertRaises(ValueError): project.metadata(self.path)
        self.assertEqual(project.metadata(self.path,0)["track_count"],1)

    def test_no_external_reference(self):
        dest=self.root.parent/"other.plist"
        dest.write_bytes(self.desc.read_bytes())
        self.desc.unlink()
        self.desc.symlink_to(dest)
        with self.assertRaises(ValueError): project.metadata(self.path)

    def test_unavailable_metadata_does_not_hide_live_state(self):
        self.desc.write_bytes(b"bad")
        live={"project_path":self.path,"track_count":4}
        self.assertEqual(project.attach_saved(live)["live"],live)
        self.assertIsNone(project.attach_saved(live)["saved"])


class GuardTests(unittest.TestCase):
    def test_compressor_does_not_open_or_apply_by_default(self):
        with patch.object(server, "request", return_value={}) as req:
            server.logic_compressor("Session",1,"Bass","Audio 40",threshold_db=-19)
            self.assertEqual(req.call_args.args,("compressor",))
            args=req.call_args.kwargs
            self.assertFalse(args["allow_editor"])
            self.assertFalse(args["apply"])
            self.assertEqual(args["threshold_db"],-19)
            self.assertIsNone(args["auto_release"])
            self.assertIsNone(args["output_gain_db"])
            self.assertIsNone(args["mix_percent"])

    def test_compressor_output_controls(self):
        with patch.object(server, "request", return_value={}) as req:
            server.logic_compressor("Session",1,"Bass","Internal",output_gain_db=1.5,mix_percent=0)
            self.assertEqual(req.call_args.kwargs["output_gain_db"],1.5)
            self.assertEqual(req.call_args.kwargs["mix_percent"],0)
            self.assertFalse(req.call_args.kwargs["apply"])
            for args in ({"mix_percent":0},{"output_gain_db":0}):
                with self.assertRaises(ValueError):
                    server.logic_compressor("Session",1,"Bass","Audio 40",plugin="TDR Nova",**args)
            self.assertEqual(req.call_count,1)

    def test_plugin_snapshot_is_read_only(self):
        with patch.object(server, "request", return_value={"editors":[]}) as req:
            self.assertEqual(server.logic_plugin_displays(), {"editors":[]})
            req.assert_called_once_with("plugin_displays")

    def test_switch_preview_default(self):
        with patch.object(server, "request", return_value={}) as req:
            server.logic_track_switch("test", 2, "Drums","solo",True)
            self.assertIs(req.call_args.kwargs["apply"],False)
            server.logic_transport("test","play",False)
            self.assertIs(req.call_args.kwargs["apply"],False)
            server.logic_track_switch("test", 2, "Drums","expanded",True)
            self.assertIs(req.call_args.kwargs["apply"],False)
            server.logic_fullscreen("test",True)
            self.assertIs(req.call_args.kwargs["apply"],False)
    def test_recording_unknown_or_wrong_window_blocks_midi(self):
        with patch.object(midi,"macro") as transmit:
            for live in ({"window":"x"},{"window":"x","recording":True},{"window":"y","recording":False}):
                with patch.object(server,"request",return_value=live):
                    with self.assertRaises(ValueError): server.logic_macro("x",2,3,True)
            transmit.assert_not_called()
    def test_mapping_boundaries(self):
        api=Mock()
        api.logic_midi_is_open.return_value=1
        api.logic_midi_send.return_value=0
        with patch.object(midi, "_load",return_value=api):
            for slot in range(1,5):
                res=midi.macro(slot,127,False)
                self.assertEqual(res["cc"],79+slot)
                self.assertFalse(res["sent"])
            api.logic_midi_send.assert_not_called()
            for s,v in [(0,127),(5,30),(1,128),(1,-1),(True,0)]:
                with self.assertRaises(ValueError):midi.macro(s,v,True)
            api.logic_midi_send.assert_not_called()
            self.assertFalse(midi.macro(2,34,True)["confirmed_by_logic"])
            api.logic_midi_send.assert_called_once_with(2,34)
            api.logic_midi_is_open.return_value=0
            with self.assertRaises(RuntimeError):midi.macro(1,127,True)


if __name__=="__main__":
    unittest.main()
