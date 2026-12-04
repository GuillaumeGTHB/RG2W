# Security: what is protected, what is not

RG2W is a guitar project, not a security product. This document says **honestly** what the code protects, so that you
can decide with full knowledge.

## The model: a trusted network

The web page (port 80, plain HTTP) and its API have **no authentication**, except for the terminal (below). Anyone who
can reach the guitar over the network can, among other things:

- change, delete or overwrite presets, change the effects chain, the volume, the settings;
- shut the guitar down or restart its service;
- start or stop a recording, download or delete the recordings, backups and logs;
- change the configured WiFi network (page *Settings → Network*), which can cut off access to the guitar;
- **create and download a backup** (*Settings → Backup*), which contains `wifi.txt` among other things (see below).

So only connect it to a network where you trust every device (your home network, not a public WiFi or a gig venue's).
The fallback access point is protected by a password (see [`06-wifi.md`](06-wifi.md)); **choose your own**, the default
password is public.

## The web terminal

The *Terminal* tab runs commands **with the rights of the `rg2w` user** (15 seconds maximum per command).
On the prototype this user can also become `root` without a password (`sudo`), so giving access to the terminal
amounts to giving full control of the system.

The tab as it looks, and the notice shown while it is disabled ([step by step](03-web-page.md#8-terminal-tab)):

<img src="images/web/tm-01-disabled.png" width="330" alt="The notice shown while the web terminal is disabled"> <img src="images/web/tm-02-password-field.png" width="330" alt="The terminal password field">

How it is protected:

- **disabled by default**: as long as the file `/etc/guitarfx/terminal_password` does not exist (or contains fewer than
  4 characters), the server refuses every command and the page shows how to enable it;
- the password is **re-read on every request**: enabling, changing or removing it does not require a restart;
- it is compared in constant time; after 5 wrong attempts in a row, the terminal locks for 60 seconds; each wrong attempt is slowed down by one second;
- the file belongs to `rg2w`, mode `0600`, and is **not** included in backups made from the page.

```bash
sudo python3 tools/deploy.py --random-terminal-password   # enables, shows the password once
sudo python3 tools/deploy.py --set-terminal-password      # enables, you type the password
sudo python3 tools/deploy.py --disable-terminal           # disables
```

Limits to be aware of:

- traffic is **unencrypted HTTP**: the password and the commands travel in clear over the network; only enable the
  terminal on a trusted network, and disable it when you no longer need it;
- the minimum length of the password is only 4 characters, for convenience: the lock slows guessing down to 5 attempts per
  minute, but a short password remains easy to guess for someone who can reach the page; choose a longer one if the network
  is not strictly yours;
- the protection against repeated attempts is in memory (it starts again from zero when the service restarts);
- the password typed in the page stays in the field as long as the page is open.

Until this repository was prepared, this password was **hard-coded in the code and in the page**; the new behaviour has
not yet been tried on the guitar itself (it is covered by the automated tests).

## WiFi

- The page **no longer receives the WiFi password**: it only knows that there is one (empty field = keep the current one).
  Before, the server sent the password in clear and the page displayed it.
- `/boot/firmware/wifi.txt` contains the password in clear (it is a text file on the boot partition, readable by any
  program on the guitar and by anyone who has the SD card).
- The WiFi service never writes this password to its log, and its NetworkManager profiles stay in memory.

## Backups made from the page

*Settings → Backup → + Create backup* produces `/home/rg2w/Backup_DD_MM_YY_HHhMM.tar.gz`. It contains, among other things:
`/boot/firmware/wifi.txt`, the folder of the "golden" NetworkManager profiles (`/etc/NetworkManager/system-connections-golden/`,
if it exists), `/etc/sudoers.d/`, your presets and your usage statistics.

The *Backup* drawer ([step by step](03-web-page.md#725-backup)):

<img src="images/web/st-26-backup-files.png" width="330" alt="The list of backups and the Create backup button">

> **Never publish a backup** (public GitHub repository, forum, message). It contains your WiFi password. If that happens:
> change that password on your router right away, then update the guitar.

Backups can be downloaded by anyone who can reach the page (same remark as above). They do not contain the terminal
password.

## `sudo` rights

The files in `src/etc/sudoers.d/` list what the programs need:

| File | Rule | Why |
|---|---|---|
| `guitarfx-shutdown` | `shutdown`, `reboot`, `modprobe` without a password | shutdown from the button / the page; reloading the WM8960 driver |
| `guitarfx-backup` | `tar`, `rm`, `chown` without a password | create / delete backups and recordings |
| `guitarfx-cpu` | `tee` on the CPU governor | "performance" mode at startup |

These rules are broad: `tar`, `rm` and `chown` run as `root` can modify any file. The WiFi service is restarted by the page
with `sudo systemctl restart guitarfx-wifi`, which assumes that `rg2w` already has a broader `sudo` (this is the case on
the prototype). `tools/deploy.py` checks each file with `visudo -c` before installing it.

The `guitarfx-wifi` service runs as `root` (it drives NetworkManager, `rfkill` and `iw`); it only reads
`/boot/firmware/wifi.txt` and opens no network port.

## Before publishing or sharing anything

**Never** put in a public repository: `wifi.txt`, a `*.nmconnection`, a `Backup_*.tar.gz` backup, the `terminal_password`
file, or `stats.json` (usage history). This repository's `.gitignore` excludes them.

## Reporting a security problem

Open an *issue* describing the problem **without including any password or secret**.
