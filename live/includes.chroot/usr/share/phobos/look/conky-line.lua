-- SPDX-License-Identifier: GPL-3.0-or-later
-- ${lua_parse line VARIABLE}: a thin line, filled up to the percentage that the
-- conky variable gives. Conky's own bars always have a frame around them.
local length = 24
function conky_line(name, argument)
    local variable = argument and (name .. " " .. argument) or name
    local percent = tonumber(conky_parse("${" .. variable .. "}")) or 0
    local full = math.max(0, math.min(length, math.floor(percent / 100 * length + 0.5)))
    return "${color DB6B35}" .. string.rep("━", full) .. "${color 4A362D}" .. string.rep("━", length - full)
end
