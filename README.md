# My Configs

- [Version](#versions)
  - [Bash](#bash)
  - [Git](#git)
  - [MacOS Only](#macos-only)
  - [Nvim](#nvim)
  - [Tmux](#tmux)
- [Scripts](#scripts)
- [Claude Setup](./llm/README.md)
- [Setup](#setup)
  - [Prerequisites](#prerequisites)
  - [Install](#install)

---

## Versions

### Bash

Lenovo Ubuntu WSL ():

```
GNU bash, version 5.1.16(1)-release (x86_64-pc-linux-gnu)
Copyright (C) 2020 Free Software Foundation, Inc.
License GPLv3+: GNU GPL version 3 or later <http://gnu.org/licenses/gpl.html>
```

MacOS (Monday, 14-Sep-26 01:25:14PM EST):

```
/opt/homebrew/bin/bash

GNU bash, version 5.2.37(1)-release (aarch64-apple-darwin24.0.0)
Copyright (C) 2022 Free Software Foundation, Inc.
License GPLv3+: GNU GPL version 3 or later <http://gnu.org/licenses/gpl.html>
```

### Git

Lenovo Ubuntu WSL ():

```
git version 2.34.1
```

MacOS (Friday, 18-Dec-26 08:25:10AM EST):

```
git version 2.56.0
```

### MacOS Only

Aerospace (Friday, 18-Dec-26 08:24:46AM EST):

```
aerospace CLI client version: 0.22.2-Beta fe2dc612e3712514cf0a080643f9c7aa7eaaf6fd
AeroSpace.app server version: 0.22.2-Beta fe2dc612e3712514cf0a080643f9c7aa7eaaf6fd
```

Ghostty (Friday, 18-Dec-26 10:52:56AM EST):

```
Ghostty 1.4.0

Version
  - version: 1.4.0
  - channel: stable
Build Config
  - Zig version   : 0.17.0
  - build mode    : .fast
  - app runtime   : .none
  - font engine   : .coretext
  - renderer      : renderer.generic.Renderer(renderer.Metal)
  - libxev        : kqueue
```

### Nvim

Lenovo Ubuntu WSL ():

```
NVIM v0.9.4
Build type: Release
LuaJIT 2.1.1692716794
```

MacOS (Monday, 14-Sep-26 01:40:52PM EST):

```
NVIM v0.10.3
Build type: Release
LuaJIT 2.1.1734355927
Run "nvim -V1 -v" for more info
```

### Tmux

Lenovo Ubuntu WSL ():

```
tmux 3.2a
```

MacOS (Monday, 14-Sep-26 01:42:10PM EST):

```
tmux 3.5a
```

## Scripts

| Name         | Functionality                                                                                                                                                                                                              |
| ------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `session.sh` | Uses `fzf` to find a project and start a tmux session. If the session already exists, will attach to it. Uses the directory name as the session name and creates two windows, `code` and `shell`.                          |
| `setup.sh`   | My initial machine setup for dotfile symlinks, etc. If a file matches but is no a symlink, backs it up. If a symlink already exists, just skips. Also re-sources some config files (such as `.bashrc`, `.tmux.conf`, etc.) |
| `review-patch.sh` | Applies a patch to the current git repo without staging it, then opens Neovim in Diffview to review it. Refuses to run if the patch does not apply cleanly or the repo has uncommitted changes. |
| `claude-sandbox.sh` | Runs Claude Code in a Docker container that can only reach its own clone of the current repo, kept in `~/projects/claude/`. The real repo is mounted read-only, the repo's `project-knowledge/` folder is added to the session, and its `other/` folder is hidden. See the [Claude setup guide](./llm/README.md). |

## Setup

Clone this repo:

```bash
git clone git@github.com:seankim658/dotfiles.git ~/projects/personal/dotfiles
```

### Prerequisites

**Core**:

- `git`
- `tmux`
- `fzf`
- `neovim` >= 0.10
  - A nerd font
  - `ripgrep` (`Telescope` dependency)
  - `fd` (`Telescope` dependency)
- _Linux only:_ `xclip` (`tmux` clipboard integration)
- Docker (`claude-sandbox.sh`)

**Language toolchains**:

- `rustup`
  - Then `rustup component add rust-analyzer`
- `Node.js` (via `nvm`)
- `prettier-plugin-astro` (`npm i -g prettier-plugin-astro`)
- Python 3
- Deno (`peek.nvim` dependency)

**MacOS**:

- Homebrew
  - Then `brew install bash bash-completion@2 git`
  - Then set Homebrew bash as the login shell:
    `echo /opt/homebrew/bin/bash | sudo tee -a /etc/shells && chsh -s /opt/homebrew/bin/bash`
- `Aerospace`
- `Ghostty`

### Install

```bash
~/projects/personal/dotfiles/scripts/setup.sh
```


Git identity lives in an untracked `~/.gitconfig.local`, so each machine can use its own name and email.
Git refuses to commit until it exists. Create it with:

```bash
git config --file ~/.gitconfig.local user.name "Your Name"
git config --file ~/.gitconfig.local user.email "you@example.com"
```

This symlinks everything into place and re-sources `.bashrc` / `.tmux.conf`. On first launch, `lazy.nvim` bootstraps 
itself, installs all plugins pinned in `lazy-lock.json`, and `mason-tool-installer` installs the LSPs/formatters/linters 
listed in `nvim/lua/configs/mason.lua`.
