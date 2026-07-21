-- webcompat.lua -- Web (love.js) compatibility shims for Balatro.
--
-- love.js builds LÖVE without pthread support, so love.thread cannot spawn
-- OS threads. Balatro already falls back to main-thread audio when
-- G.F_SOUND_THREAD is false (see functions/misc_functions.lua), but the save
-- pipeline is hard-wired through the save_manager thread's channel.
--
-- This file reimplements engine/save_manager.lua's request handlers
-- synchronously and exposes WEB_SAVE_CHANNEL, a drop-in replacement for the
-- thread channel: game.lua pushes to G.SAVE_MANAGER.channel exactly as
-- before, and on Web the write happens inline instead of on a worker.
--
-- The 'done' message the real thread pushes back onto the channel is never
-- consumed by main-thread code, so it is intentionally not reproduced.

-- Balatro's whole procedural-generation layer (functions/misc_functions.lua
-- pseudoseed/pseudorandom/pseudorandom_element) seeds math.random with a
-- fractional value in [0, 1) - pseudohash() and pseudoseed() both reduce
-- their result modulo 1. Desktop Balatro runs on LuaJIT, whose
-- math.randomseed consumes the seed's full double bit pattern, so distinct
-- fractional seeds really do produce distinct sequences.
--
-- love.js has no pthreads AND no JIT (LuaJIT cannot target wasm32), so it
-- runs stock PUC-Lua 5.1, whose math.randomseed does `srand(luaL_checkint(...))`
-- - the seed is truncated to a C int first. Every seed in [0, 1) truncates to
-- 0, so every pseudorandom-seeded math.random() call collapses to the exact
-- same underlying rand() state and becomes fully deterministic given the
-- same argument count. This is silently wrong nearly everywhere (shops,
-- editions, etc. stop varying), but it is fatal in
-- functions/common_events.lua create_card()'s pool-resample loop:
--   local it = 1
--   while center == 'UNAVAILABLE' do
--     it = it + 1
--     center = pseudorandom_element(_pool, pseudoseed(_pool_key..'_resample'..it))
--   end
-- pseudorandom_element reseeds and draws an index on every call, so once the
-- (now-constant) chosen index lands on an 'UNAVAILABLE' pool slot, the loop
-- never terminates - a silent, un-yielding infinite loop on the only thread
-- the browser has, which freezes the tab with no error or stack trace.
--
-- Fix: spread the seed's fractional precision across the full C-int range
-- before handing it to the real math.randomseed, instead of letting the
-- integer cast truncate it away. pseudoseed() values carry ~13 significant
-- decimal digits (see the %.13f formatting in misc_functions.lua), so
-- multiplying by 1e13 before reducing modulo a large range preserves that
-- precision as integer variation. This also leaves ordinary large integer
-- seeds (e.g. G.SEED below) well distributed rather than colliding.
if love.system.getOS() == 'Web' then
    local real_randomseed = math.randomseed
    function math.randomseed(seed)
        seed = tonumber(seed) or 0
        real_randomseed(math.floor((seed * 1e13) % 2147483647))
    end
end

WEB_SAVE_CHANNEL = {}

local function handle_save_request(request)
    if not request then return end

    -- Saves progress for settings, unlocks, alerts and discoveries
    if request.type == 'save_progress' then
        local prefix_profile = (request.save_progress.SETTINGS.profile or 1)..''
        if not love.filesystem.getInfo(prefix_profile) then love.filesystem.createDirectory( prefix_profile ) end
        prefix_profile = prefix_profile..'/'

        if not love.filesystem.getInfo(prefix_profile..'meta.jkr') then
            love.filesystem.append( prefix_profile..'meta.jkr', 'return {}' )
        end

        local meta = STR_UNPACK(get_compressed(prefix_profile..'meta.jkr') or 'return {}')
        meta.unlocked = meta.unlocked or {}
        meta.discovered = meta.discovered or {}
        meta.alerted = meta.alerted or {}

        local _append = false

        for k, v in pairs(request.save_progress.UDA) do
            if string.find(v, 'u') and not meta.unlocked[k] then
                meta.unlocked[k] = true
                _append = true
            end
            if string.find(v, 'd') and not meta.discovered[k] then
                meta.discovered[k] = true
                _append = true
            end
            if string.find(v, 'a') and not meta.alerted[k] then
                meta.alerted[k] = true
                _append = true
            end
        end
        if _append then compress_and_save( prefix_profile..'meta.jkr', STR_PACK(meta)) end

        compress_and_save('settings.jkr', request.save_progress.SETTINGS)
        compress_and_save(prefix_profile..'profile.jkr', request.save_progress.PROFILE)

    -- Saves the settings file
    elseif request.type == 'save_settings' then
        compress_and_save('settings.jkr', request.save_settings)
        compress_and_save(request.profile_num..'/profile.jkr', request.save_profile)

    -- Saves the metrics file
    elseif request.type == 'save_metrics' then
        compress_and_save('metrics.jkr', request.save_metrics)

    -- Saves any notifications
    elseif request.type == 'save_notify' then
        local prefix_profile = (request.profile_num or 1)..''
        if not love.filesystem.getInfo(prefix_profile) then love.filesystem.createDirectory( prefix_profile ) end
        prefix_profile = prefix_profile..'/'

        if not love.filesystem.getInfo(prefix_profile..'unlock_notify.jkr') then love.filesystem.append( prefix_profile..'unlock_notify.jkr', '') end
        local unlock_notify = get_compressed(prefix_profile..'unlock_notify.jkr') or ''

        if request.save_notify and not string.find(unlock_notify, request.save_notify) then
            compress_and_save( prefix_profile..'unlock_notify.jkr', unlock_notify..request.save_notify..'\n')
        end

    -- Saves the run
    elseif request.type == 'save_run' then
        local prefix_profile = (request.profile_num or 1)..''
        if not love.filesystem.getInfo(prefix_profile) then love.filesystem.createDirectory( prefix_profile ) end
        prefix_profile = prefix_profile..'/'

        compress_and_save(prefix_profile..'save.jkr', request.save_table)
    end
end

function WEB_SAVE_CHANNEL:push(request)
    -- Saving on the main thread can stall a frame on large run saves; it is
    -- correct and simple, and Balatro's F_SAVE_TIMER throttles frequency.
    local ok, err = pcall(handle_save_request, request)
    if not ok then
        print('[webcompat] save failed: '..tostring(err))
    end
end

function WEB_SAVE_CHANNEL:pop() return nil end
function WEB_SAVE_CHANNEL:demand() return nil end
