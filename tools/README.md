# tools/

Two scripts, both run from the root of the repository.

| File | What it does |
|---|---|
| `deploy.py` | **installs or updates the software on the guitar**: copies [`src/`](../src/) to the guitar's file system, fixes owners and permissions, sets up the services, and keeps a backup of what it replaces. Always start with `sudo python3 tools/deploy.py --dry-run`: it lists what would be done and changes nothing. All the options: `python3 tools/deploy.py --help` |
| `i18n_audit.py` | checks the French translation of the web page (`src/usr/local/share/guitarfx/web/lang/Français.txt`): a text with no translation, a translation nothing uses, a duplicate. Run `python3 tools/i18n_audit.py` after changing a text of the page ([08 · Customising](../docs/08-customising.md#add-a-language)); all is well when it ends with `nothing to report` |

Where to read more:

- the installation step that uses `deploy.py`: [05 · Installation](../docs/05-installation.md);
- updating, backing up and undoing an update (`--restore`): [09 · Maintenance](../docs/09-maintenance.md);
- the web terminal password options (`--random-terminal-password`, `--set-terminal-password`, `--disable-terminal`):
  [07 · Security](../docs/07-security.md);
- every command of the guide in one page: [14 · Command cheat sheet](../docs/14-cheatsheet.md).
