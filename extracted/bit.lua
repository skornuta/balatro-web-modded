-- bit.lua -- Pure Lua 5.1 replacement for the LuaJIT "bit" module.
--
-- love.js runs an interpreted Lua 5.1 (LuaJIT cannot target wasm32), so the
-- native `bit` C module is absent. Balatro only needs bxor/lshift/rshift
-- (misc_functions.lua string hash), but the full LuaJIT bit API is provided
-- for safety. Semantics follow LuaJIT: operands are normalized to unsigned
-- 32-bit integers, results are returned as signed 32-bit numbers where the
-- LuaJIT API specifies that (tobit/bnot/band/bor/bxor return signed).

local floor = math.floor
local MOD = 0x100000000 -- 2^32

local function norm(n)
    n = tonumber(n) or 0
    n = n % MOD
    return n -- 0 .. 2^32-1
end

local function signed(n)
    if n >= 0x80000000 then return n - MOD end
    return n
end

-- Generic bitwise op over 32 bits. op(a, b) takes two 0/1 ints.
local function bitwise(op)
    return function(a, b)
        a, b = norm(a), norm(b)
        local res, bitval = 0, 1
        for _ = 1, 32 do
            local abit = a % 2
            local bbit = b % 2
            if op(abit, bbit) == 1 then res = res + bitval end
            a = (a - abit) / 2
            b = (b - bbit) / 2
            bitval = bitval * 2
        end
        return signed(res)
    end
end

local band = bitwise(function(a, b) return a * b end)
local bor  = bitwise(function(a, b) return (a + b > 0) and 1 or 0 end)
local bxor = bitwise(function(a, b) return (a ~= b) and 1 or 0 end)

local function bnot(a)
    return signed(MOD - 1 - norm(a))
end

local function lshift(a, s)
    s = tonumber(s) or 0
    if s < 0 then return nil end -- handled below via rshift wrapper
    return signed((norm(a) * 2 ^ s) % MOD)
end

local function rshift(a, s)
    s = tonumber(s) or 0
    if s < 0 then return nil end
    return signed(floor(norm(a) / 2 ^ s))
end

local function arshift(a, s)
    a = norm(a)
    s = tonumber(s) or 0
    local fill = (a >= 0x80000000) and (2 ^ s - 1) * 2 ^ (32 - s) or 0
    return signed(floor(a / 2 ^ s) + fill)
end

local function rol(a, s)
    a = norm(a)
    s = (tonumber(s) or 0) % 32
    return signed((a * 2 ^ s + floor(a / 2 ^ (32 - s))) % MOD)
end

local function ror(a, s)
    a = norm(a)
    s = (tonumber(s) or 0) % 32
    return signed(floor(a / 2 ^ s) + (a % 2 ^ s) * 2 ^ (32 - s))
end

local function bswap(a)
    a = norm(a)
    local b0 = a % 256
    local b1 = floor(a / 256) % 256
    local b2 = floor(a / 65536) % 256
    local b3 = floor(a / 16777216) % 256
    return signed(b0 * 16777216 + b1 * 65536 + b2 * 256 + b3)
end

local function tobit(a)
    return signed(norm(a))
end

local function tohex(a, n)
    a = norm(a)
    n = n or 8
    local s = string.format("%08x", a)
    if n < 0 then
        s = s:sub(1, -n)
    else
        s = s:sub(-n)
    end
    return s
end

-- Shift wrappers so negative counts flip direction, like LuaJIT.
local function lshift_w(a, s)
    s = tonumber(s) or 0
    if s < 0 then return rshift(a, -s) end
    return lshift(a, s)
end
local function rshift_w(a, s)
    s = tonumber(s) or 0
    if s < 0 then return lshift(a, -s) end
    return rshift(a, s)
end

local bit = {
    band = band, bor = bor, bxor = bxor, bnot = bnot,
    lshift = lshift_w, rshift = rshift_w, arshift = arshift,
    rol = rol, ror = ror, bswap = bswap,
    tobit = tobit, tohex = tohex,
}

-- Stub the `jit` global so main-thread code touching jit.arch / jit.off()
-- (main.lua line 1, engine/profile.lua) does not crash on plain Lua 5.1.
if not _G.jit then
    _G.jit = {
        arch = "wasm32",
        os = "Web",
        version = "Lua 5.1 (love.js, no JIT)",
        status = function() return false end,
        off = function() end,
        on = function() end,
        flush = function() end,
    }
end

return bit
