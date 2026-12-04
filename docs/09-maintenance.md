# Maintenance: updates, backups, logs and tests

This chapter is about **keeping the guitar healthy** once it works: updating its software, undoing an update, making and using
backups, finding the logs, looking after the battery, and running the automated tests.

## Everyday care

- **Shut down before you cut the power** (long press on the button, or *Settings → Shutdown*). Like every Raspberry Pi, the guitar
  keeps its system on an SD card that can be damaged by a power cut.
- **Keep the repository on the Pi** (`~/RG2W`): it is what you use to update, and what `deploy.py --restore` and your own changes
  rely on.
- **Copy your recordings to a computer** and delete them from the guitar: WAV files are not compressed and the card is not large.
- **Do not publish** a backup, a log or `wifi.txt` ([`07-security.md`](07-security.md#before-publishing-or-sharing-anything)).

## Updating the software

With git:

```bash
cd ~/RG2W
git pull
sudo python3 tools/deploy.py --dry-run      # read-only: what would change
sudo python3 tools/deploy.py                # the update
```

Without git (the release zip): extract the new zip next to the old folder and run the script from there.

```bash
unzip ~/RG2W-<new version>.zip -d ~/RG2W-new
cd ~/RG2W-new
sudo python3 tools/deploy.py --dry-run
sudo python3 tools/deploy.py
```

The dry run lists every file with a mark: `+` new, `~` updated, `m` permissions to fix, `=` kept because it is **your data**.
What the update does and does not do:

| It does | It does not |
|---|---|
| copies the files that changed, and sets their permissions | overwrite your presets, `plugins_ui.json` or the Bluetooth sounds (use `--force-data` to do so on purpose) |
| copies every file it replaces to `/var/backups/rg2w/<date>/`, with a list | touch the network configuration |
| checks each `sudoers` file with `visudo -c` before installing it | restart the WiFi service (it could cut your SSH session) |
| restarts the `guitarfx` service (add `--no-restart` to skip this) | |

Two cases need a manual step:

- the **WiFi program** changed: `sudo systemctl restart guitarfx-wifi` (your SSH session or the page may drop for a moment);
- **Python** was updated by `apt`: run `sudo python3 tools/deploy.py --first-install` again, so that the new Python may listen on
  port 80 (see [`10-troubleshooting.md`](10-troubleshooting.md)).

## Undoing an update

Every run that replaces a file prints the folder of its backup and the command to undo it:

```bash
ls /var/backups/rg2w/                                            # one folder per run
sudo python3 tools/deploy.py --restore /var/backups/rg2w/<date> --dry-run   # what would be put back
sudo python3 tools/deploy.py --restore /var/backups/rg2w/<date>
sudo systemctl restart guitarfx
```

The restoration puts back the files that were replaced, removes the files that the installation had created, and **keeps** any
file that was modified after the installation (it says so).

## The kinds of backup

| Backup | Made by | Where it is | What it holds | Use it to |
|---|---|---|---|---|
| **Installation backup** | `tools/deploy.py`, at each run that replaces a file | `/var/backups/rg2w/<date>/` | the files that were replaced | undo an update |
| **System backup** | *Settings → Backup → System → + Create backup* | `/home/rg2w/Backup_DD_MM_YY_HHhMM.tar.gz` | the programs, the services, the settings, the presets, the statistics, the WiFi settings (see below) | rebuild the guitar after a card failure |
| **My presets** | *Settings → Backup → Presets → Save my presets* | `/usr/local/share/guitarfx/presets/backup/` | a copy of all your presets | go back to your presets after an experiment |
| **Factory version** | *Settings → Backup → Presets → Save as factory* | `/usr/local/share/guitarfx/presets/factory/` | a permanent reference set of presets, which *My presets* never changes | reset all the presets in one tap |

**What a system backup contains**: the programs of `/usr/local/bin/` (including the compiled `mod-host`), the data folder
`/usr/local/share/guitarfx/`, the services, the NetworkManager overlay and its known-good profiles, the WirePlumber settings,
`/etc/bluetooth/main.conf`, `/boot/firmware/config.txt`, `cmdline.txt` and **`wifi.txt`**, the `sudoers` and real-time rules, and
the `pi-ina219` module installed for the user. It does **not** contain the terminal password, the recordings, or the packages
installed by `apt` (including ToobAmp).

> **Warning**: a system backup contains your WiFi password. Download it to your own computer with the **⇓** button and keep it
> private. Never publish it.

### Restoring a system backup

There is no one-tap restoration: a backup is a standard `tar` archive, whose paths are relative to `/`. On a Raspberry Pi that
has the base system, the user `rg2w` and the packages of [`05-installation.md`](05-installation.md) (steps 2 and 3):

```bash
tar tzf Backup_DD_MM_YY_HHhMM.tar.gz | head     # look inside first
sudo tar xzf Backup_DD_MM_YY_HHhMM.tar.gz -C /  # put every file back where it was
sudo reboot
```

> **Note**: this restoration has been used on the author's guitar (the last full rebuild restored the application files and the
> compiled `mod-host` from a backup), but not with this exact command on a blank card. The page also carries the **installation
> procedure** itself: *Settings → Backup → System → Show procedure*, so that it is at hand even without this guide.

### Saving and restoring presets

- **Save my presets** / **Restore my backup**: a personal restore point. Make one before you experiment. Saving again **replaces**
  the previous copy; restoring replaces **all** the current presets by the saved ones (the presets you created since are lost).
- **Save as factory** / **Restore factory version**: a second, permanent set that *Save my presets* never touches. **There is no
  factory set until you save one** (the page answers *No factory version saved*): do it once, when your presets are the way you
  want to be able to return to.
- **Delete custom presets**: removes everything that you created (the five delivered presets are kept).
- By hand: `cp -a /usr/local/share/guitarfx/presets ~/presets-copy`.

The buttons are explained in [`03-web-page.md`](03-web-page.md#734-my-backup-presets).

## Logs

| Where | What | Lifetime |
|---|---|---|
| `journalctl -u guitarfx -n 100 --no-pager` | the main program (web server, startup) | **volatile**: lost at power-off |
| `journalctl -u guitarfx-wifi -n 50 --no-pager` | what the WiFi service decided | volatile |
| `/tmp/mod-host.log` | the plugin engine | lost at power-off |
| `/tmp/gpio.log` | the program of the physical controls | lost at power-off |
| `/tmp/bt-agent.log`, `/tmp/bt-notify.log`, `/tmp/bt-trust.log` | Bluetooth pairing, sounds and trusted devices | lost at power-off |
| `/tmp/tuner_pwrecord.log` | the tuner | lost at power-off |
| `/home/rg2w/Log_problem_YYYYMMDD-HHMMSS.txt` | written by the guitar when it detects a serious audio problem that it could not repair itself: whether `mod-host` answers, whether the audio chain is linked, the date | **kept**; listed in *Settings → Recordings & Logs* |

Because most logs are in `/tmp`, **copy them before you shut the guitar down** if you are looking for a fault that you have just
reproduced. When you ask for help, send the output of the commands of [`10-troubleshooting.md`](10-troubleshooting.md#asking-for-help)
and the last problem log, **never** a backup or `wifi.txt`.

## The battery

- **Percentage and runtime** are estimates (coulomb counting from the INA219, re-synchronised on the voltage). If they look wrong
  after a long rest, or after you changed the cells, use *Settings → General → Reset* (battery counter).
- **Changing the cells**: use cells of the same capacity, or set `CELL_MAH` to the **real** capacity of the new ones
  ([`08-customising.md`](08-customising.md#change-the-battery-pack)), then reset the counter. Never remove the protection board.
- **Checking the sensor**: `i2cdetect -y 1` must show `40`.

## Stopping the guitar's programs

To stop the programs without deleting anything (for example to test something else on the Pi):

```bash
sudo systemctl disable --now guitarfx guitarfx-wifi
```

There is no uninstall script: `deploy.py --restore` undoes the files of one run, and the data stays in
`/usr/local/share/guitarfx/`.

## Tests

The repository has automated tests. They run on a PC with fake hardware.

```bash
sudo apt install python3-flask python3-pip     # or: pip install flask
pip install playwright && playwright install chromium   # only for the browser tests
bash tests/run_all.sh            # everything (about 1 minute)
bash tests/run_all.sh --quick    # without the real-time GPIO and browser tests (a few seconds)
```

What is checked: the deployment script on a fake file system (`test_deploy.py`), the web server route by route
(`test_web.py`), the WiFi supervisor against a fake NetworkManager (`test_wifi.py`), the GPIO daemon with fake button,
encoder and pot (`test_gpio.py`), the page in a real browser (`test_ui.py`), and the repository content: presets,
scripts, services, translations, documentation links, absence of personal data (`test_content.py`). None of these
tests touches the network or the system of the machine running them.

The tests prove the logic of the code, **not** the electrical or audio behaviour of a real guitar.
