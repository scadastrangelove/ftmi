-- Load as an action in REAPER. Read the current project without changing it.
-- TSV times are project seconds. Each item reports its active take only.
local r = reaper
local folder = r.GetResourcePath() .. '/FTMI'
r.RecursiveCreateDirectory(folder, 0)
local target = folder .. '/inventory-' .. os.date('%Y%m%d-%H%M%S') .. '-' .. r.genGuid() .. '.tsv'
local f = assert(io.open(target .. '.part', 'w'))
local function row(...)
  local fields = {}
  for i = 1, select('#', ...) do
    local x = select(i, ...)
    fields[i] = tostring(x):gsub('[%c]', ' ')
  end
  assert(f:write(table.concat(fields, '\t'), '\n'))
end

local function midi(take, track, item)
  local ok, notes, cc, text = r.MIDI_CountEvts(take)
  if not ok then return row('unreadable', track, item) end
  row('midi', track, item, notes, cc, text)
  local time = function(p) return r.MIDI_GetProjTimeFromPPQPos(take, p) end
  for i = 0, notes - 1 do
    local found, _, muted, a, b, channel, pitch, velocity = r.MIDI_GetNote(take, i)
    if found then row('note', track, item, time(a), time(b), channel + 1, pitch, velocity, muted) end
  end
  for i = 0, cc - 1 do
    local found, _, muted, p, kind, channel, a, b = r.MIDI_GetCC(take, i)
    if found then row('channel', track, item, time(p), channel + 1, kind, a, b, muted) end
  end
end

local function inventory()
  row('project', r.CountTracks(0), r.GetProjectLength(0), r.Master_GetTempo())
  for i = 0, r.CountTempoTimeSigMarkers(0) - 1 do
    local ok, pos, _, _, bpm, num, den, linear = r.GetTempoTimeSigMarker(0, i)
    if ok then row('tempo', pos, bpm, num, den, linear) end
  end
  for i = 1, r.CountTracks(0) do
    local tr = r.GetTrack(0, i - 1)
    local _, name = r.GetTrackName(tr)
    row('track', i, r.GetTrackGUID(tr), name, r.GetMediaTrackInfo_Value(tr, 'B_MUTE'),
        r.GetMediaTrackInfo_Value(tr, 'I_SOLO'), r.GetMediaTrackInfo_Value(tr, 'I_FOLDERDEPTH'))
    for slot = 1, r.TrackFX_GetCount(tr) do
      local ok, fx = r.TrackFX_GetFXName(tr, slot - 1, '')
      if ok then row('fx', i, slot, fx, r.TrackFX_GetEnabled(tr, slot - 1)) end
    end
    for j = 1, r.CountTrackMediaItems(tr) do
      local it = r.GetTrackMediaItem(tr, j - 1)
      local take = r.GetActiveTake(it)
      local val = function(key) return r.GetMediaItemInfo_Value(it, key) end
      row('item', i, j, val('D_POSITION'), val('D_LENGTH'), val('B_MUTE'), val('B_LOOPSRC'), r.CountTakes(it))
      if take then
        row('take', i, j, r.GetMediaItemTakeInfo_Value(take, 'D_STARTOFFS'),
            r.GetMediaItemTakeInfo_Value(take, 'D_PLAYRATE'))
        if r.TakeIsMIDI(take) then
          midi(take, i, j)
        else
          local src = r.GetMediaItemTake_Source(take)
          local file = src and r.GetMediaSourceFileName(src) or ''
          row('audio', i, j, file:match('[^/\\]+$') or '')
        end
      end
    end
  end
  row('complete')
end

local success, message = pcall(inventory)
assert(f:close())
assert(success, message)
assert(os.rename(target .. '.part', target))
-- Avoid adding a redundant undo point for a read-only action.
r.defer(function() end)
