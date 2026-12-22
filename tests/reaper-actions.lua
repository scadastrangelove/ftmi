-- No DAW, only the methods the actions are allowed to call.
local scripts = 'skills/build-reaper/scripts/'
local function always(x) return function() return x end end
local function index(_, i) return i + 1 end
local function same(x) return x end
local function noop() end
local names = {'MIDI / Guitar\nLead', 'Audio / Mix', 'MIDI / Bass', 'MIDI / Print', 'User keys'}
local inserts = {[3] = 'Existing'}
local added, undo, refresh, failed = 0, 0, 0, false
reaper = {
  GetResourcePath = always(arg[1]), RecursiveCreateDirectory = noop, genGuid = always('GUID'),
  CountTracks = always(#names), GetProjectLength = always(3), Master_GetTempo = always(120),
  CountTempoTimeSigMarkers = always(1),
  GetTempoTimeSigMarker = function() return true,0,0,0,120,4,4,false end,
  GetTrack = index, GetTrackGUID = same,
  GetTrackName = function(i) return true,names[i] end, GetMediaTrackInfo_Value = always(0),
  TrackFX_GetCount = function(i) return inserts[i] and 1 or 0 end,
  TrackFX_GetFXName = function(i) return true,inserts[i] end, TrackFX_GetEnabled = always(true),
  CountTrackMediaItems = always(1), GetTrackMediaItem = same, GetActiveTake = same,
  CountTakes = always(1), GetMediaItemInfo_Value = always(0), GetMediaItemTakeInfo_Value = always(0),
  GetMediaItemTake_Source = same, GetMediaSourceFileName = always('/private/band.wav'),
  TakeIsMIDI = function(i) return i ~= 2 and i ~= 4 end,
  MIDI_CountEvts = function() return true,1,1,0 end,
  MIDI_GetProjTimeFromPPQPos = function(_,p) return p/960 end,
  MIDI_GetNote = function() return true,false,false,0,960,2,60,95 end,
  MIDI_GetCC = function() return true,false,false,0,176,2,1,64 end,
  defer = noop, GetOS = always('macOS-arm64'), GetPlayState = always(1),
  CountSelectedTracks = always(#names), GetSelectedTrack = index,
  Undo_BeginBlock2 = function() undo = undo + 1 end,
  Undo_EndBlock2 = function() undo = undo - 1 end,
  PreventUIRefresh = function(n) refresh = refresh + n end,
  TrackFX_AddByName = function(i,fx)
    assert(i == 1 and fx == 'AUi: DLSMusicDevice (Apple)' and refresh == 1 and undo == 1)
    if failed then return -1 end
    inserts[i] = fx
    added = added + 1
    return 0
  end
}
dofile(scripts .. 'inspect.lua')
local action = scripts .. 'add-gm.lua'
dofile(action)
assert(added == 0)
reaper.GetPlayState = always(0)
dofile(action)
dofile(action)
assert(added == 1 and refresh == 0 and undo == 0)
assert(inserts[3] == 'Existing' and inserts[4] == nil and inserts[5] == nil)
inserts[1], failed = nil, true
local ok, err = pcall(dofile, action)
assert(not ok and err:find('unavailable') and refresh == 0 and undo == 0)
