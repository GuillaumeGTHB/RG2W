# Matériel et câblage

Ce document décrit ce que le **code** attend, avec le schéma de câblage du prototype ci-dessous. Tout composant
électriquement équivalent à ceux de la liste convient. **Vérifiez le câblage avec un multimètre avant de mettre sous
tension** — une erreur sur une batterie lithium n'est pas une erreur à faire deux fois.

## Schéma de câblage

![Schéma de câblage de RG2W : Raspberry Pi Zero 2 W + bonnet WM8960, iRig UA, deux modules ampli XYSP-5W, batterie 2×18650 avec BMS 2S, chargeur 2S, convertisseur MP1584, INA219, bouton RGB, encodeur EC11, potentiomètres push-pull et LED](images/schema-cablage.jpg)

*Schéma réalisé par l'auteur du projet (fichier : [`images/schema-cablage.jpg`](images/schema-cablage.jpg), à ouvrir en grand : le texte est lisible).*

Les étoiles rouges marquent les composants **d'origine de la guitare** intégrés tels quels (jack de sortie, potentiomètres de
volume et de tonalité) : leurs connexions d'origine sont conservées, même si elles ne sont pas dessinées.

Ce que le schéma montre, en résumé :

- **Audio** : guitare → jack de sortie → interface **iRig UA** → port USB de données du Pi. La sortie casque (`EARPHONE`) du
  bonnet **WM8960** alimente les deux modules ampli **XYSP‑5W** et une prise jack 3,5 mm « écouteurs » sur le panneau.
- **Alimentation** : 2 × 18650 en série → **BMS 2S 8,4 V** → (interrupteur push‑pull du potentiomètre de volume) → convertisseur
  **MP1584 réglé sur 5 V** → entrée d'alimentation du Pi. Un **chargeur 2S MRB045** avec prise USB‑C de panneau recharge le pack,
  avec sa propre LED.
- **Mesure** : module **INA219** sur la ligne batterie, lu en I²C par le Pi (5 V broche 2, masse broche 6, SCL GPIO3, SDA GPIO2).
- **Amplis** : 5 V pris sur la broche 4 du Pi ; la broche de coupure (*mute*) des deux modules est commandée par le **GPIO 22**.
- **Commandes** : bouton RGB lumineux, LED d'état, encodeur EC11 et potentiomètre push‑pull de la tonalité (GPIO 4), voir le
  brochage plus bas.

## Liste du matériel

| Fonction | Composant | Remarque |
|---|---|---|
| Ordinateur | Raspberry Pi Zero 2 W | 4 cœurs ; le cœur n° 3 est réservé au traitement audio (voir *fonctionnement*) |
| Stockage | carte microSD 16 Go ou plus | Raspberry Pi OS Lite 64 bits (Debian 13 « Trixie ») |
| Entrée guitare | interface USB **IK Multimedia iRig UA** | le nom de la carte son (`alsa_input.usb-IK_Multimedia_iRig_UA-00…`) est écrit dans le code ; une autre interface USB demande de changer `INPUT_SOURCE` dans `guitarfx_chain.py` et la règle WirePlumber `55-no-auto-irig.conf` |
| Sortie audio | bonnet I²S à codec **WM8960** (Raspberry Pi Zero + WM8960 HAT) | utilisé avec l'overlay `wm8960-soundcard` ; sa sortie casque alimente les amplis |
| Amplification | 2 × module ampli **XYSP‑5W** | alimentés en 5 V ; leur coupure (*mute*) est commandée par le Pi (anti‑« pop » et mode casque) |
| Haut-parleurs | 2 × haut-parleurs adaptés aux amplis | |
| Mesure batterie | module **INA219** (I²C, adresse `0x40`) | résistance de shunt de 0,1 Ω |
| Batterie | 2 × **18650** en série (2S1P), 3 500 mAh | plage de tension utilisée : 6,0 V (vide) à 8,2 V (plein) ; ≈ 21,5 Wh utilisables |
| Protection | **BMS 2S 8,4 V** (coupure basse vers 6,0 V) | **indispensable** : le logiciel mesure, il ne protège pas |
| Charge | chargeur **2S MRB045** + prise USB‑C de panneau + LED de charge | |
| Alimentation du Pi | convertisseur DC‑DC **MP1584** réglé sur 5 V | dimensionné pour le Pi + les deux amplis ; **réglez la tension à vide avant de brancher le Pi** |
| Commandes | 1 bouton poussoir métallique **RGB 6 V** (à impulsion, LED RVB intégrée) ; 1 encodeur **EC11 Bourns** avec poussoir ; 2 potentiomètres **push‑pull** (volume : interrupteur d'alimentation ; tonalité : GPIO 4) ; 1 LED 3–6 V d'état | brochage ci-dessous |

> **À vérifier sur votre exemplaire** : sur le schéma, les cellules dessinées portent l'inscription « ICR18650 1800 mAh »,
> alors que la légende et le code (`CELL_MAH = 3500`) comptent 3 500 mAh par cellule. Seule la capacité **réelle** de vos cellules compte :
> si elle diffère, corrigez `CELL_MAH` (voir ci-dessous), sinon le pourcentage et l'autonomie affichés seront faux.

Remplacer les batteries par un pack de capacité différente : modifier `CELL_MAH`, `CELLS_SERIES`,
`CELLS_PARALLEL`, `V_MIN`, `V_MAX` en tête de la section « BATTERIE » de `guitarfx-web.py`.

## Brochage GPIO (numérotation BCM)

| Broche BCM | Fonction | Détails |
|---|---|---|
| **17** | bouton principal | contre la masse, pull‑up interne activé |
| **5 / 6 / 13** | LED RGB : rouge / verte / bleue | PWM logiciel à 200 Hz ; un niveau haut allume la couleur |
| **23 / 24** | encodeur rotatif : A / B | pull‑up interne |
| **25** | poussoir de l'encodeur | contre la masse, pull‑up interne |
| **16** | LED d'état | allumée pendant le démarrage ; éteinte quand tout va bien ; clignote vite (30 s) si une erreur du système audio est détectée ; bref flash toutes les 5 s quand un appareil Bluetooth est connecté |
| **22** | coupure des amplis XYSP‑5W | **niveau haut = amplis coupés** ; mis à haut dès le démarrage du programme |
| **4** | potentiomètre push‑pull de la tonalité | niveau haut au repos, **bas = potard tiré** ; l'autre fil à la masse (broche 9) ; pull‑up interne |
| 2 / 3 | I²C (INA219) | bus 1 — activé par `dtparam=i2c_arm=on` |
| 18 / 19 / 20 / 21 | I²S (WM8960) | activé par `dtparam=i2s=on` et `dtoverlay=wm8960-soundcard` |

L'USB passe par le connecteur de données du Pi (le contrôleur est forcé en mode « host » par
`dtoverlay=dwc2,dr_mode=host`).

## Comportement des commandes

- **Bouton** : 1 clic = preset suivant ; 2 clics = preset précédent ; appui long (≥ 1 s) = extinction propre
  (amplis coupés, statistiques sauvegardées, LED qui clignote, `shutdown now`).
- **Encodeur** : rotation = volume ; 1 clic = affiche le niveau de batterie sur la LED ; appui long (≥ 1 s) = accordeur.
- **Potard push‑pull de la tonalité** (GPIO 4) : tiré = amplis coupés et volume « casque » ; relâché en moins de 2 s = démarre ou arrête
  l'enregistrement ; relâché après plus de 2 s = reprise normale du son.
- **Potard push‑pull du volume** : interrupteur **matériel** marche/arrêt de l'alimentation (il n'est pas lu par le logiciel).
- **LED RGB** : couleur du preset actif. Au démarrage, couleur selon le niveau de batterie
  (rouge ≤ 25 %, orange ≤ 50 %, bleu ≤ 75 %, vert au‑delà).
- **Mode veille** (réglable depuis la page) : extinction automatique après *N* minutes sans signal sur l'entrée guitare.

## Réglages système liés au matériel

Fichier `/boot/firmware/config.txt`, section `[all]` (le script de déploiement les ajoute s'ils manquent) :

```
dtparam=i2s=on
dtoverlay=wm8960-soundcard
dtparam=i2c_arm=on
dtoverlay=dwc2,dr_mode=host
```

Fichier `/boot/firmware/cmdline.txt` (une seule ligne ; ajouter à la fin, séparé par une espace) :

```
isolcpus=3 rcu_nocbs=3
```

Cela réserve le cœur n° 3 : `mod-host` y est lancé avec `taskset -c 3`, sans être perturbé par le reste du système.
`cmdline.txt` doit rester sur **une seule ligne** ; ne jamais y mettre `systemd.run=` (le démarrage se bloque).

Module noyau : `i2c-dev` (chargé par `/etc/modules-load.d/i2c-dev.conf`) pour que l'INA219 soit lisible depuis Python.

Limites temps réel : `/etc/security/limits.d/audio.conf` donne au groupe `audio` la priorité temps réel 95 et la
mémoire verrouillée illimitée ; l'utilisateur `rg2w` doit appartenir au groupe `audio` (c'est le cas par défaut
pour le premier utilisateur de Raspberry Pi OS).
