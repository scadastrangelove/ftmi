-- Only installed under a new disposable resource path. The path is never
-- interpolated as Lua code. No user actions or existing startup script run.
local profile = reaper.GetResourcePath()
local function read(name)
  local f = io.open(profile .. "/" .. name, "r")
  if not f then return end
  local s = f:read("*l")
  f:close()
  return s
end
local expected = read("expected.txt")
if not expected or not expected:match("/Trial%.rpp$") then return end
local function isolated()
  local p, file = reaper.EnumProjects(-1, "")
  return p and file == expected and not reaper.EnumProjects(1, "")
    and reaper.GetPlayState() == 0 and reaper.CountTracks(0) == 4
end
local deadline = reaper.time_precise() + 40
local function finish()
  if not isolated() then return end
  if read("finish.txt") ~= expected then return reaper.defer(finish) end
  -- Scoped to this hidden worker only. Never dispatch a desktop quit.
  if reaper.IsProjectDirty(0) ~= 0 then reaper.Main_SaveProject(0, false) end
  if isolated() and reaper.IsProjectDirty(0) == 0 then reaper.Main_OnCommand(40004, 0) end
end
local function start()
  if not isolated() then
    if reaper.time_precise() < deadline then reaper.defer(start) end
    return
  end
  reaper.SetExtState("MCPBridge", "cfg_open_on_start", "0", false)
  dofile(profile .. "/Scripts/mcp_bridge.lua")
  reaper.defer(finish)
end
reaper.defer(start)
