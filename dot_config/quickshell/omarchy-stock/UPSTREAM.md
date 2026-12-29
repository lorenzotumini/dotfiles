# Stock Omarchy shell profile

This profile vendors the Omarchy 4.6.3 shell from upstream commit
`470ba00c2fc246eaa5903863d9a81c48225687e1`.

Upstream: <https://github.com/omacom/omarchy>

The `shell`, `bin`, `config`, `default`, `applications`, `themes`, `icons`,
`migrations`, and `install` trees are copied from that release. Executable
files only carry chezmoi's `executable_` source prefix; their installed names
and contents remain upstream-compatible.

No vendor patches are currently applied: Qt 6.12 `Commons.Color` qualification
(PR #14553) is included upstream.

The complete set of 24 themes from the pinned release is included verbatim.
Bundled wallpapers live outside this repository in `~/.config/omarchy/backgrounds`
(cloned from `omacom/omarchy-themes-backgrounds`), matching upstream's split;
themes without local images fall back to `omarchy-theme-bg-generate`.

The runtime does not put this snapshot's complete `bin/` tree on `PATH`.
`../omarchy-core` exposes a reviewed command allowlist and symlinks the shell,
themes, icons, localization, and template boundaries into a desktop-only
profile.

Runtime packages added for this profile:

- Direct: `brightnessctl`, `ddcutil`, `gum`, `hyprsunset`, `inotify-tools`,
  `jq`, `libvips`, `power-profiles-daemon`, `qrencode`, `socat`, `uwsm`,
  `wtype`, and `yaru-icon-theme` (AUR; provides the per-theme Nautilus folder
  colors).
- Dependencies pulled by pacman: `cfitsio`, `i2c-tools`, `imath`, `libcgif`,
  `libimagequant`, `openexr`, `openjph`, `python-dbus`, and `python-pyxdg`.

The upstream `/etc/pam.d/omarchy-lock-password` policy is installed so the
Quickshell lock screen can authenticate. The pinned `omarchy-dns` helper is
also installed at `/usr/bin/omarchy-dns`; no passwordless sudo rule is used,
so DNS changes go through graphical Polkit authorization.
