# SPDX-License-Identifier: GPL-3.0-or-later
# shellcheck shell=bash
# Loaded by the interactive shells of new users, zsh and bash alike. Aliases
# only exist at the prompt, never in scripts, and no standard command changes
# its options: ls stays ls, the newer tools have names of their own.
export STARSHIP_CONFIG="${STARSHIP_CONFIG:-$([ -f ~/.config/starship.toml ] && echo ~/.config/starship.toml || echo /usr/share/phobos/look/starship.toml)}"
export LESS="${LESS:--FRX}"
export BAT_THEME="${BAT_THEME:-ansi}"
export FZF_DEFAULT_COMMAND="fdfind --type f --hidden --exclude .git"
export FZF_DEFAULT_OPTS="--height 40% --layout reverse --border rounded --prompt '❯ ' --pointer '▌' \
--color bg+:#231A16,fg:#B8A398,fg+:#F1E6DE,hl:#DB6B35,hl+:#F0A06A,border:#6E5A50,prompt:#DB6B35,pointer:#DB6B35,info:#8C766A,header:#7FA6B8,marker:#9DB36B,spinner:#E3B04B"
export EZA_COLORS="di=1;38;2;240;160;106:ln=38;2;127;166;184:ex=38;2;157;179;107:da=38;2;184;163;152:uu=38;2;184;163;152:gu=38;2;140;118;106:sn=38;2;241;230;222:sb=38;2;184;163;152:hd=4;38;2;184;163;152"
export LS_COLORS="${LS_COLORS:-di=1;38;2;240;160;106:ln=38;2;127;166;184:ex=38;2;157;179;107}"

alias ls='ls --color=auto'
alias grep='grep --color=auto'
alias diff='diff --color=auto'
alias ip='ip --color=auto'
alias ll='eza -l --git --group-directories-first --time-style=long-iso'
alias la='eza -la --git --group-directories-first --time-style=long-iso'
alias lt='eza --tree --level=2 --group-directories-first'
# Debian renames these two, because other packages had the names first.
alias bat='batcat'
alias fd='fdfind'
alias preview="fzf --preview 'batcat --color=always --style=numbers --line-range=:200 {}'"
alias ..='cd ..'
alias ...='cd ../..'
alias please='sudo $(fc -ln -1)'
alias clock='tty-clock -c -C 3 -s'
alias pipes='pipes-sh -c 1 -c 3 -c 9 -c 11'
alias matrix='cmatrix -C red'

# The greeting: once per terminal window, never over ssh or on a text console.
if [ -n "${WINDOWID:-}" ] && [ "${PHOBOS_GREETED:-}" != "$WINDOWID" ] && [ -t 1 ] && [ -z "${SSH_TTY:-}" ]; then
    export PHOBOS_GREETED="$WINDOWID"
    if [ "${COLUMNS:-$(tput cols)}" -ge 84 ]; then
        PHOBOS_VERSION="$(cat /usr/share/phobos/version 2>/dev/null)" \
            fastfetch --config /usr/share/phobos/look/fastfetch.jsonc 2>/dev/null
    else
        printf '\n  \033[38;2;219;107;53mPhobOS™\033[0m  tools: phobos tools\n           practise: phobos lab up\n           help: phobos --help\n\n'
    fi
fi
