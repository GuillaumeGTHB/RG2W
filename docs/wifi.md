# WiFi

Le Pi Zero 2 W n'a que le WiFi 2,4 GHz. Un petit service (`guitarfx-wifi`, fichier
`src/usr/local/bin/guitarfx-wifi.py`) s'occupe de la connexion pour que la guitare soit **toujours joignable** :
sur votre réseau si possible, sinon sur son propre point d'accès.

## Le fichier `wifi.txt`

Emplacement : `/boot/firmware/wifi.txt` (la partition de démarrage est lisible depuis un PC : carte SD dans le lecteur).
Modèle commenté : [`examples/wifi.txt.example`](../examples/wifi.txt.example). `tools/deploy.py --first-install` le crée s'il
n'existe pas (réseau vide, mot de passe de point d'accès aléatoire).

```
SSID=MonReseau
PASSWORD=MonMotDePasse
#HIDDEN=1
#AP_SSID=RG2W
#AP_PASSWORD=un-mot-de-passe-a-vous
```

| Clé | Rôle |
|---|---|
| `SSID` | réseau à rejoindre (32 octets au plus). Vide = pas de réseau demandé |
| `PASSWORD` | 8 à 63 caractères, ou 64 chiffres hexadécimaux ; vide = réseau ouvert |
| `HIDDEN` | `1`, `yes`, `true`, `oui` ou `on` si le réseau ne diffuse pas son nom |
| `AP_SSID` | nom du point d'accès de secours (défaut `RG2W`) |
| `AP_PASSWORD` | mot de passe du point d'accès de secours, 8 à 63 caractères (défaut : `rg2w-guitar`, **connu de tous**, voir plus bas) |

Règles de lecture : une ligne commençant par `#` est un commentaire ; **un commentaire doit être sur sa propre ligne**
(tout ce qui suit le `=` fait partie de la valeur) ; le fichier peut venir du Bloc-notes (BOM, fins de ligne Windows) ;
les clés ne sont pas sensibles à la casse. Un réglage invalide (SSID trop long, mot de passe de moins de 8 caractères)
est ignoré et signalé dans le journal.

## Ce que fait le service

Au démarrage :

1. il laisse NetworkManager finir sa propre connexion automatique (jusqu'à 45 s : le Pi Zero 2 W démarre lentement) ;
2. si `wifi.txt` demande un réseau et qu'il est à portée, il s'y connecte (profil `rg2w-wifi`) ;
3. sinon il garde ou reprend un réseau **déjà connu** du système (par exemple celui saisi dans Raspberry Pi Imager) ;
4. sinon il crée le **point d'accès de secours** : réseau WPA2 `RG2W`, adresse de la guitare `192.168.4.1`.
   Connectez un téléphone à ce réseau, ouvrez `http://192.168.4.1`, onglet *Réglages → Network*.

Ensuite il surveille toutes les 20 s :

- réseau perdu depuis plus de 60 s → nouvelle tentative ;
- point d'accès actif **sans aucun client** → il retente le réseau toutes les 2 minutes (le partage de connexion d'un
  téléphone peut être allumé après le Pi) ;
- point d'accès **utilisé par un appareil** → jamais coupé. Il faut `iw` pour savoir s'il y a des clients ; sans `iw`, le
  point d'accès n'est quitté qu'au prochain démarrage.

Les profils créés par le service (`rg2w-wifi`, `rg2w-ap`) ne sont **jamais écrits sur le disque** (`nmcli … save no`) :
ils disparaissent à l'arrêt et sont recréés au démarrage. Le service n'enregistre aucun mot de passe dans le journal.

## Changer de réseau

- **Depuis la page** : *Réglages → Network → Edit network*, puis *Save*. La page propose ensuite « Apply now ? » : en
  acceptant, le service WiFi est relancé tout de suite (la page perd la connexion le temps que le Pi change de réseau ;
  sa nouvelle adresse s'affiche en haut de la page). En refusant, le changement est pris au prochain démarrage.
  Le mot de passe actuel n'est jamais renvoyé à la page ; laisser le champ vide conserve le mot de passe en place
  (seulement si le nom du réseau ne change pas).
- **À la main** : éditer `wifi.txt` (SSID/PASSWORD), puis `sudo systemctl restart guitarfx-wifi`.

> L'enregistrement depuis la page écrit dans `/boot/firmware/wifi.txt` avec les droits de l'utilisateur `rg2w`. Si la page
> répond par une erreur de permission, la partition de démarrage est montée sans écriture pour cet utilisateur sur votre
> système : modifiez le fichier en SSH (`sudo nano`). Ce point n'a pas été vérifié sur une installation neuve.

## Le point d'accès de secours et son mot de passe

Sans `AP_PASSWORD` valide dans `wifi.txt`, le point d'accès utilise le mot de passe par défaut `rg2w-guitar`, écrit dans le
code donc **public**. Quiconque se trouve à portée peut alors rejoindre le point d'accès (pendant qu'il est actif) et
joindre la page de la guitare. Choisissez le vôtre : `deploy.py --first-install` en génère un au hasard quand il crée
`wifi.txt` ; si vous avez déjà un `wifi.txt`, ajoutez la ligne `AP_PASSWORD=…`.

Le point d'accès est sur le canal 6, en WPA2 (CCMP) ; NetworkManager distribue les adresses aux clients (partage de
connexion `ipv4.method shared`, qui utilise `dnsmasq`, présent sur la guitare d'origine).

## Pas d'économie d'énergie WiFi

`src/etc/NetworkManager/conf.d/99-rg2w-wifi-powersave.conf` désactive l'économie d'énergie de la puce WiFi
(`wifi.powersave = 2`), qui provoque des coupures et de la latence sur la page. Vérification après un démarrage complet :
`iw dev wlan0 get power_save` doit répondre `off`.

## Dépannage

```bash
journalctl -u guitarfx-wifi -n 50 --no-pager     # ce que le service a décidé
nmcli device status                              # état de wlan0
nmcli connection show --active
iw dev wlan0 station dump                        # appareils connectés (en mode point d'accès)
```

| Symptôme | Piste |
|---|---|
| Le Pi n'apparaît pas sur le réseau | attendre 2 minutes, puis chercher le réseau `RG2W` ; vérifier le pays de régulation WiFi (Raspberry Pi Imager ou `raspi-config`) |
| Bloqué sur le point d'accès alors que le réseau est revenu | normal tant qu'un appareil est connecté au point d'accès ; sinon attendre 2 à 3 minutes |
| « Password required » en enregistrant depuis la page | vous avez changé le nom du réseau sans saisir son mot de passe |
| Mot de passe refusé | le journal le dit ; le service retourne au réseau connu ou au point d'accès |

Voir aussi [`../extras/nm-overlay/README.md`](../extras/nm-overlay/README.md) pour protéger un profil de secours.
