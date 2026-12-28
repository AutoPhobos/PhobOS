-- SPDX-License-Identifier: GPL-3.0-or-later
-- The desktop widget: time, date, load and firewall state on the dark side of
-- the wallpaper. /usr/lib/phobos/widget starts it and passes the screen size;
-- every length below is meant for a screen 1080 pixels high.
local width = tonumber(os.getenv("PHOBOS_WIDTH") or "") or 1920
local height = tonumber(os.getenv("PHOBOS_HEIGHT") or "") or 1080
local scale = math.max(0.72, math.min(height / 1080, width / 1700))
local function px(n) return math.floor(n * scale + 0.5) end

local function font(name, size) return string.format("${font %s:pixelsize=%d}", name, px(size)) end
-- Small text stays readable on small screens.
local small = math.max(15, 13 / scale)
local label = "${color B8A398}" .. font("Inter:medium", small)
local value = "${color F1E6DE}" .. font("Inter:medium", small)

conky.config = {
    alignment = "top_left",
    -- Beside the column of desktop icons, a little above the middle.
    gap_x = px(168),
    gap_y = px(300),
    minimum_width = px(480),
    maximum_width = px(560),
    own_window = true,
    own_window_class = "conky",
    own_window_title = "PhobOS widget",
    own_window_type = "desktop",
    own_window_hints = "undecorated,below,sticky,skip_taskbar,skip_pager",
    own_window_transparent = false,
    own_window_argb_visual = true,
    own_window_argb_value = 0,
    double_buffer = true,
    use_xft = true,
    draw_shades = false,
    draw_borders = false,
    draw_graph_borders = false,
    border_inner_margin = 0,
    border_outer_margin = 0,
    update_interval = 2,
    cpu_avg_samples = 2,
    net_avg_samples = 2,
    total_run_times = 0,
    lua_load = "/usr/share/phobos/look/conky-line.lua",
    out_to_x = true,
    default_color = "F1E6DE",
    format_human_readable = true,
    short_units = true,
}

-- The date follows the system's language, so the labels do the same.
local german = (os.getenv("LC_ALL") or os.getenv("LC_TIME") or os.getenv("LANG") or ""):sub(1, 2) == "de"
local words = german
    and { cpu = "Prozessor", memory = "Speicher", disk = "Platte", of = "von", on = "an", off = "aus" }
    or { cpu = "Processor", memory = "Memory", disk = "Disk", of = "of", on = "on", off = "off" }

local line_font = font("JetBrains Mono:bold", 12)
local function row(name, text, percent)
    return label .. name .. "${goto " .. px(108) .. "}" .. line_font
        .. "${lua_parse line " .. percent .. "}${goto " .. px(292) .. "}${voffset -" .. px(3) .. "}"
        .. value .. text .. "\n${voffset " .. px(8) .. "}"
end

conky.text = "${color F1E6DE}" .. font("Inter Display:light", 118) .. "${time %H:%M}\n"
    .. "${voffset -" .. px(66) .. "}" .. "${color F0A06A}" .. font("Inter Display:medium", 25)
    .. "${time %A, %d %B}\n${voffset " .. px(20) .. "}"
    .. row(words.cpu, "${cpu cpu0} %", "cpu cpu0")
    .. row(words.memory, "${mem} " .. words.of .. " ${memmax}", "memperc")
    .. row(words.disk, "${fs_used /} " .. words.of .. " ${fs_size /}", "fs_used_perc /")
    .. label .. "Firewall" .. "${goto " .. px(108) .. "}"
    .. "${if_match \"${execi 20 /usr/lib/phobos/firewall-state}\" == \"on\"}"
    .. "${color 9DB36B}" .. words.on .. "${else}${color E3B04B}" .. words.off .. "${endif}"
