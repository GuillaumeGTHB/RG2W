# Examples

| File | Purpose |
|---|---|
| `wifi.txt.example` | commented template of the `/boot/firmware/wifi.txt` file (see [`../docs/06-wifi.md`](../docs/06-wifi.md)) |
| `presets/custom_*.json` | sample presets, **not installed by default** |

## Sample presets

These are the custom presets of the prototype: amp and effect settings in a given style ("Scorpions Lead",
"Slash Lead", "JCM800"…). Their names cite guitarists or songs **as a mere indication of style**; they do not reproduce
any recording. To try one:

```bash
sudo cp examples/presets/custom_jcm800.json /usr/local/share/guitarfx/presets/
sudo chown rg2w:rg2w /usr/local/share/guitarfx/presets/custom_jcm800.json
sudo systemctl restart guitarfx
```

They assume that the Guitarix, Calf, Zam and ToobAmp plugins are installed (see [`../docs/05-installation.md`](../docs/05-installation.md)).
If a plugin is missing, the preset loads without it. The `order` field determines the position in the list; you can
change it from the page (*Presets*).
