-- @description Z3RO Stem Splitter - Separate selected audio item into aligned stems
-- @version 0.1.0
-- @author Studio Z3RO
-- @about
--   Calls the bundled Z3RO Stem Splitter engine in the background.
--   Initial integration supports one unedited, single-take audio item.
--   The original item is preserved.

local APP_NAME = "Z3RO Stem Splitter"
local DEFAULT_MODEL = "htdemucs.yaml"
local SIX_STEM_MODEL = "htdemucs_6s.yaml"
local MODE_MENU = table.concat({
  "1 - Playback e voz",
  "2 - Bateria e playback",
  "3 - Baixo e playback",
  "4 - Guitarra e playback",
  "5 - Bateria, baixo, guitarra, voz e outros"
}, "|")

local function msg(text)
  reaper.ShowMessageBox(tostring(text), APP_NAME, 0)
end

local function trim(s)
  return (s:gsub("^%s+", ""):gsub("%s+$", ""))
end

local function quote(s)
  -- Windows command-line quoting; double quotes inside a path are invalid on Windows.
  return '"' .. tostring(s):gsub('"', '') .. '"'
end

local function read_status(path)
  local f = io.open(path, "r")
  if not f then return nil end
  local data = f:read("*a")
  f:close()
  local result = {}
  for line in data:gmatch("[^\r\n]+") do
    local k, v = line:match("^([%w_]+)=(.*)$")
    if k then result[k] = v end
  end
  return result
end

local function source_path(take)
  local source = reaper.GetMediaItemTake_Source(take)
  if not source then return nil end
  local filename = reaper.GetMediaSourceFileName(source)
  if not filename or filename == "" then return nil end
  return filename
end

local function validate_item(item)
  if reaper.CountTakes(item) ~= 1 then
    return false, "O item precisa ter apenas um take."
  end
  local take = reaper.GetActiveTake(item)
  if not take or reaper.TakeIsMIDI(take) then
    return false, "Selecione um item de áudio, não MIDI."
  end
  if math.abs(reaper.GetMediaItemTakeInfo_Value(take, "D_PLAYRATE") - 1.0) > 0.000001 then
    return false, "Este primeiro teste aceita somente áudio sem alteração de velocidade."
  end
  if math.abs(reaper.GetMediaItemTakeInfo_Value(take, "D_STARTOFFS")) > 0.000001 then
    return false, "Este primeiro teste não aceita áudio com deslocamento interno (start offset)."
  end
  if reaper.GetTakeNumStretchMarkers(take) > 0 then
    return false, "Este primeiro teste não aceita itens com stretch markers."
  end
  if reaper.TakeFX_GetCount(take) > 0 then
    return false, "Este primeiro teste não aceita efeitos inseridos no take."
  end
  for _, key in ipairs({"D_FADEINLEN", "D_FADEOUTLEN", "D_FADEINLEN_AUTO", "D_FADEOUTLEN_AUTO"}) do
    if reaper.GetMediaItemInfo_Value(item, key) > 0.000001 then
      return false, "Este primeiro teste aceita somente itens sem fades."
    end
  end
  local src = source_path(take)
  if not src or not reaper.file_exists(src) then
    return false, "Não foi possível localizar o arquivo de áudio original."
  end
  local ext = (src:match("%.([^%.]+)$") or ""):lower()
  local allowed = {wav=true, mp3=true, flac=true, m4a=true, aac=true, ogg=true, aiff=true, aif=true}
  if not allowed[ext] then
    return false, "Formato de áudio ainda não suportado nesta integração."
  end
  local source = reaper.GetMediaItemTake_Source(take)
  local source_length = reaper.GetMediaSourceLength(source)
  local item_length = reaper.GetMediaItemInfo_Value(item, "D_LENGTH")
  local loop_source = reaper.GetMediaItemInfo_Value(item, "B_LOOPSRC") > 0.5

  -- A looped REAPER item may be longer than its source file. Split the
  -- original source once, then recreate the same loop length on each stem.
  if not loop_source and math.abs(source_length - item_length) > 0.02 then
    return false, "Este primeiro teste exige o arquivo completo. Itens com loop ativo são aceitos."
  end
  return true, {
    path = src,
    item_length = item_length,
    loop_source = loop_source
  }
end

local function app_exe_path()
  local resource = reaper.GetResourcePath()
  local app_root = reaper.GetExePath()
  local roots = { resource }
  if app_root and app_root ~= "" and app_root ~= resource then
    roots[#roots + 1] = app_root
  end
  local candidates = {}
  for _, root in ipairs(roots) do
    candidates[#candidates + 1] = root .. "\\Scripts\\Z3RO Stem Splitter\\Z3RO_Stem_Splitter.exe"
    candidates[#candidates + 1] = root .. "\\UserPlugins\\Z3RO Stem Splitter\\Z3RO_Stem_Splitter.exe"
    candidates[#candidates + 1] = root .. "\\Scripts\\Z3RO Stem Splitter\\Z3RO Stem Splitter.exe"
    candidates[#candidates + 1] = root .. "\\UserPlugins\\Z3RO Stem Splitter\\Z3RO Stem Splitter.exe"
  end
  for _, candidate in ipairs(candidates) do
    if reaper.file_exists(candidate) then return candidate end
  end
  return nil, table.concat(candidates, "\n")
end

local function unique_job_dir()
  local base = os.getenv("LOCALAPPDATA") or os.getenv("TEMP") or "."
  local root = base .. "\\Z3RO\\StemSplitter\\ReaperJobs"
  reaper.RecursiveCreateDirectory(root, 0)
  local stamp = os.date("%Y%m%d_%H%M%S") .. "_" .. tostring(math.floor((reaper.time_precise() % 1) * 1000000))
  local path = root .. "\\" .. stamp
  reaper.RecursiveCreateDirectory(path, 0)
  return path
end

local function import_stems(files, position, item_length, loop_source)
  local project = 0
  local selected_items = {}
  for i = 0, reaper.CountMediaItems(project) - 1 do
    local it = reaper.GetMediaItem(project, i)
    if reaper.IsMediaItemSelected(it) then selected_items[#selected_items + 1] = it end
  end
  local selected_tracks = {}
  for i = 0, reaper.CountTracks(project) - 1 do
    local tr = reaper.GetTrack(project, i)
    if reaper.IsTrackSelected(tr) then selected_tracks[#selected_tracks + 1] = tr end
  end

  local stem_files = {}
  for filename, filepath in pairs(files) do
    if filepath and filepath ~= "" and reaper.file_exists(filepath) then
      local stem_name = filename:gsub("\\", "/"):match("([^/]+)$") or filename
      stem_name = stem_name:gsub("%.[Ww][Aa][Vv]$", "")
      stem_files[#stem_files + 1] = { file = filepath, name = stem_name, filename = filename }
    end
  end
  table.sort(stem_files, function(a, b) return a.filename:lower() < b.filename:lower() end)
  if #stem_files == 0 then error("Nenhum arquivo de stem válido foi listado em .z3ro_job.files.") end

  reaper.Undo_BeginBlock2(project)
  reaper.PreventUIRefresh(1)
  local ok, err = pcall(function()
    for _, stem in ipairs(stem_files) do
      local idx = reaper.CountTracks(project)
      reaper.InsertTrackAtIndex(idx, false)
      local track = reaper.GetTrack(project, idx)
      if not track then error("Não foi possível criar a track " .. stem.name) end
      reaper.GetSetMediaTrackInfo_String(track, "P_NAME", stem.name, true)
      reaper.SetOnlyTrackSelected(track)
      reaper.SetEditCurPos(position, false, false)
      reaper.InsertMedia(stem.file, 0)
      local item = reaper.GetTrackMediaItem(track, 0)
      if not item then error("O item importado não foi localizado: " .. stem.filename) end
      reaper.SetMediaItemInfo_Value(item, "D_POSITION", position)
      if loop_source then
        reaper.SetMediaItemInfo_Value(item, "B_LOOPSRC", 1)
      end
      reaper.SetMediaItemInfo_Value(item, "D_LENGTH", item_length)
      reaper.SetMediaItemSelected(item, false)
    end
  end)
  reaper.PreventUIRefresh(-1)
  reaper.UpdateArrange()
  reaper.Undo_EndBlock2(project, APP_NAME .. " - importar stems", -1)
  if not ok then
    -- Do not delete tracks automatically after an unexpected partial import;
    -- leave the undo point available to the user.
    error(err)
  end
  reaper.Main_OnCommand(40297, 0) -- Track: Unselect all tracks
  for _, tr in ipairs(selected_tracks) do
    if reaper.ValidatePtr2(project, tr, "MediaTrack*") then reaper.SetTrackSelected(tr, true) end
  end
  for _, it in ipairs(selected_items) do
    if reaper.ValidatePtr2(project, it, "MediaItem*") then reaper.SetMediaItemSelected(it, true) end
  end
end

local function run()
  local count = reaper.CountSelectedMediaItems(0)
  if count ~= 1 then
    msg("Selecione exatamente um item de áudio.")
    return
  end
  local item = reaper.GetSelectedMediaItem(0, 0)
  local valid, result = validate_item(item)
  if not valid then
    msg(result)
    return
  end
  local source = result.path

  -- Show the native REAPER menu before launching the processing engine.
  gfx.init(APP_NAME, 0, 0)
  gfx.x, gfx.y = 0, 0
  local selected_mode = gfx.showmenu(MODE_MENU)
  gfx.quit()
  if not selected_mode or selected_mode < 1 or selected_mode > 5 then
    return
  end
  local model = (selected_mode == 4 or selected_mode == 5) and SIX_STEM_MODEL or DEFAULT_MODEL

  local exe, checked = app_exe_path()
  if not exe then
    msg("O motor do Z3RO Stem Splitter não foi encontrado.\n\nPasta de recursos do REAPER:\n" ..
      reaper.GetResourcePath() .. "\n\nLocais verificados:\n" .. tostring(checked))
    return
  end

  local position = reaper.GetMediaItemInfo_Value(item, "D_POSITION")
  local job = unique_job_dir()
  local status_file = job .. "\\.z3ro_job.status"
  local files_file = job .. "\\.z3ro_job.files"
  local comspec = os.getenv("COMSPEC") or ((os.getenv("WINDIR") or "C:\\Windows") .. "\\System32\\cmd.exe")
  local command = quote(comspec) .. ' /C start "" /B ' .. quote(exe) .. ' --mode ' ..
    tostring(selected_mode) .. ' --reaper-job ' .. quote(source) .. " " .. quote(job) .. " " .. quote(model)
  local launch_result = reaper.ExecProcess(command, -1)
  if launch_result == nil then
    msg("Não foi possível iniciar o motor de separação.")
    return
  end

  local last_progress = -1
  local function poll()
    local status = read_status(status_file)
    if status then
      local state = status.status or "preparing"
      local progress = tonumber(status.progress or "0") or 0
      if progress ~= last_progress then
        reaper.ShowConsoleMsg(APP_NAME .. ": " .. state .. " (" .. progress .. "%)\n")
        last_progress = progress
      end
      if state == "completed" then
        local f = io.open(files_file, "r")
        local files = {}
        if f then
          for line in f:lines() do
            line = line:gsub("\\r$", "")
            local name, path = line:match("^([^|]+)|(.+)$")
            if name and path then files[name] = path end
          end
          f:close()
        end
        local ok, err = pcall(import_stems, files, position, result.item_length, result.loop_source)
        if ok then
          msg("Separação concluída. " .. tostring((function() local n = 0; for _ in pairs(files) do n = n + 1 end; return n end)()) .. " arquivos foram importados e alinhados. O item original foi preservado.")
        else
          msg("Os stems foram gerados, mas houve uma falha na importação:\n" .. tostring(err))
        end
        return
      elseif state == "error" then
        msg("Falha na separação. Consulte o arquivo de status:\n" .. status_file)
        return
      end
    end
    reaper.defer(poll)
  end
  reaper.defer(poll)
end

run()
