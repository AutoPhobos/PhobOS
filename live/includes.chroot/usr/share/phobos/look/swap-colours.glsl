#version 330
// SPDX-License-Identifier: GPL-3.0-or-later
// Rofi takes the last 32-bit visual of the X server. On some servers its red and
// blue are swapped, which picom does not notice. This swaps them back;
// /usr/lib/phobos/compositor uses it only on such servers. Rofi is opaque there:
// picom does not draw what is behind a window whose format has no alpha.
in vec2 texcoord;
uniform sampler2D tex;
vec4 default_post_processing(vec4 c);
vec4 window_shader() {
    vec2 size = textureSize(tex, 0);
    return default_post_processing(vec4(texture2D(tex, texcoord / size, 0).bgr, 1.0));
}
