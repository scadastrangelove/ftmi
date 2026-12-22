-- Optional macOS action. Select generated MIDI tracks on a project copy.
-- Leave track mutes, transport and existing FX chains alone.
local r = reaper
if not r.GetOS():match('^OSX') and not r.GetOS():match('^macOS') then return end
if r.GetPlayState() ~= 0 then return end
local tracks = {}
for i = 0, r.CountSelectedTracks(0) - 1 do
  local tr = r.GetSelectedTrack(0, i)
  local _, name = r.GetTrackName(tr)
  if name:match('^MIDI / ') and r.TrackFX_GetCount(tr) == 0 and r.CountTrackMediaItems(tr) > 0 then
    local eligible = true
    for j = 0, r.CountTrackMediaItems(tr) - 1 do
      local take = r.GetActiveTake(r.GetTrackMediaItem(tr, j))
      if not take or not r.TakeIsMIDI(take) then eligible = false break end
    end
    if eligible then tracks[#tracks + 1] = tr end
  end
end
if #tracks == 0 then return end

r.Undo_BeginBlock2(0)
r.PreventUIRefresh(1)
local success, message = pcall(function()
  for _, tr in ipairs(tracks) do
    local slot = r.TrackFX_AddByName(tr, 'AUi: DLSMusicDevice (Apple)', false, 1)
    assert(slot >= 0, 'DLSMusicDevice unavailable. Check changes before proceeding.')
    local ok, name = r.TrackFX_GetFXName(tr, slot, '')
    assert(ok and name:find('DLSMusicDevice', 1, true), 'Unexpected instrument. Check or undo this action.')
  end
end)
r.PreventUIRefresh(-1)
r.Undo_EndBlock2(0, 'FTMI - Add Apple GM to selected MIDI tracks', -1)
assert(success, message)
