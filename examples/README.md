# Exemples

| Fichier | Rôle |
|---|---|
| `wifi.txt.example` | modèle commenté du fichier `/boot/firmware/wifi.txt` (voir [`../docs/wifi.md`](../docs/wifi.md)) |
| `presets/custom_*.json` | presets d'exemple, **non installés par défaut** |

## Presets d'exemple

Ce sont les presets personnalisés de la guitare d'origine : réglages d'amplis et d'effets de style (« Scorpions Lead »,
« Slash Lead », « JCM800 »…). Leur nom cite des guitaristes ou des morceaux **comme simple indication de style** ; ils ne
reproduisent aucun enregistrement. Pour en essayer un :

```bash
sudo cp examples/presets/custom_jcm800.json /usr/local/share/guitarfx/presets/
sudo chown rg2w:rg2w /usr/local/share/guitarfx/presets/custom_jcm800.json
sudo systemctl restart guitarfx
```

Ils supposent que les plugins Guitarix, Calf, Zam et ToobAmp sont installés (voir [`../docs/installation.md`](../docs/installation.md)).
Si un plugin manque, le preset se charge sans lui. Le champ `order` détermine la place dans la liste ; vous pouvez le
changer depuis la page (*Presets*).
