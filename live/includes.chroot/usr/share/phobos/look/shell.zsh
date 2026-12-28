# SPDX-License-Identifier: GPL-3.0-or-later
# The PhobOS look for zsh, loaded by ~/.zshrc. Put your own settings there.
HISTFILE=~/.zsh_history
HISTSIZE=20000
SAVEHIST=20000
setopt share_history hist_ignore_all_dups hist_ignore_space hist_reduce_blanks
setopt auto_cd auto_pushd pushd_ignore_dups interactive_comments no_beep
unsetopt nomatch
WORDCHARS='*?_-.[]~&;!#$%^(){}<>'

. /usr/share/phobos/look/shell-common.sh

# Completion: a menu with colours, not case sensitive
mkdir -p ~/.cache/zsh
autoload -Uz compinit
compinit -d ~/.cache/zsh/compdump
zstyle ':completion:*' menu select
zstyle ':completion:*' matcher-list 'm:{a-zA-Z}={A-Za-z}' 'r:|[._-]=* r:|=*'
zstyle ':completion:*' list-colors ${(s.:.)LS_COLORS} 'ma=48;2;122;44;21;38;2;241;230;222'
zstyle ':completion:*' group-name ''
zstyle ':completion:*:descriptions' format '%F{#F0A06A}%d%f'
zstyle ':completion:*:warnings' format '%F{#8C766A}nothing found%f'
zstyle ':completion:*' use-cache on
zstyle ':completion:*' cache-path ~/.cache/zsh

# Keys that people expect to work
bindkey -e
bindkey '^[[H' beginning-of-line '^[OH' beginning-of-line '^[[1~' beginning-of-line
bindkey '^[[F' end-of-line '^[OF' end-of-line '^[[4~' end-of-line
bindkey '^[[3~' delete-char '^[[3;5~' kill-word '^H' backward-kill-word
bindkey '^[[1;5C' forward-word '^[[1;5D' backward-word
bindkey '^[[Z' reverse-menu-complete
autoload -Uz up-line-or-beginning-search down-line-or-beginning-search
zle -N up-line-or-beginning-search
zle -N down-line-or-beginning-search
bindkey '^[[A' up-line-or-beginning-search '^[OA' up-line-or-beginning-search
bindkey '^[[B' down-line-or-beginning-search '^[OB' down-line-or-beginning-search
command -v fzf >/dev/null && eval "$(fzf --zsh)"

if [[ $TERM != linux ]] && command -v starship >/dev/null; then
    eval "$(starship init zsh)"
else
    PROMPT='%F{208}%n@%m%f %F{215}%~%f %# '
fi

# Grey suggestions from the history (right arrow takes them), then colours for
# what is being typed. The highlighter has to come last.
ZSH_AUTOSUGGEST_HIGHLIGHT_STYLE='fg=#8C766A'
ZSH_AUTOSUGGEST_STRATEGY=(history completion)
. /usr/share/zsh-autosuggestions/zsh-autosuggestions.zsh
. /usr/share/zsh-syntax-highlighting/zsh-syntax-highlighting.zsh
typeset -A ZSH_HIGHLIGHT_STYLES
ZSH_HIGHLIGHT_STYLES[command]='fg=#9DB36B'
ZSH_HIGHLIGHT_STYLES[builtin]='fg=#9DB36B'
ZSH_HIGHLIGHT_STYLES[alias]='fg=#9DB36B'
ZSH_HIGHLIGHT_STYLES[function]='fg=#9DB36B'
ZSH_HIGHLIGHT_STYLES[precommand]='fg=#E3B04B,underline'
ZSH_HIGHLIGHT_STYLES[reserved-word]='fg=#E3B04B'
ZSH_HIGHLIGHT_STYLES[unknown-token]='fg=#E8604F'
ZSH_HIGHLIGHT_STYLES[path]='fg=#F0A06A,underline'
ZSH_HIGHLIGHT_STYLES[globbing]='fg=#7FA6B8'
ZSH_HIGHLIGHT_STYLES[single-quoted-argument]='fg=#F7CDA9'
ZSH_HIGHLIGHT_STYLES[double-quoted-argument]='fg=#F7CDA9'
ZSH_HIGHLIGHT_STYLES[comment]='fg=#8C766A'
