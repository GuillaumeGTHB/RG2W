# Sécurité — ce qui est protégé, ce qui ne l'est pas

RG2W est un projet de guitare, pas un produit de sécurité. Ce document dit **honnêtement** ce que le code protège, pour que
vous décidiez en connaissance de cause.

## Le modèle : un réseau de confiance

La page web (port 80, HTTP en clair) et son API **n'ont aucune authentification**, à l'exception du terminal (plus bas).
Toute personne qui peut joindre la guitare sur le réseau peut notamment :

- changer, supprimer ou écraser des presets, changer la chaîne d'effets, le volume, les réglages ;
- éteindre la guitare ou redémarrer son service ;
- lancer ou arrêter un enregistrement, télécharger ou supprimer les enregistrements, les sauvegardes et les journaux ;
- changer le réseau WiFi configuré (page *Réglages → Network*), ce qui peut couper l'accès à la guitare ;
- **créer et télécharger une sauvegarde** (*Réglages → Backup*), qui contient notamment `wifi.txt` (voir plus bas).

Ne la branchez donc que sur un réseau où vous avez confiance en tous les appareils (votre réseau domestique, pas un WiFi
public ni celui d'un lieu de concert). Le point d'accès de secours est protégé par un mot de passe (voir [`wifi.md`](wifi.md)) ;
**choisissez le vôtre**, le mot de passe par défaut est public.

## Le terminal web

L'onglet *Terminal* exécute des commandes **avec les droits de l'utilisateur `rg2w`** (15 secondes maximum par commande).
Sur la guitare d'origine, cet utilisateur peut aussi passer `root` sans mot de passe (`sudo`), donc donner accès au terminal
revient à donner le contrôle complet du système.

Comment c'est protégé :

- **désactivé par défaut** : tant que le fichier `/etc/guitarfx/terminal_password` n'existe pas (ou contient moins de
  8 caractères), le serveur refuse toute commande et la page affiche comment l'activer ;
- le mot de passe est **relu à chaque requête** : l'activer, le changer ou le retirer ne demande pas de redémarrage ;
- il est comparé en temps constant ; après 5 erreurs de suite, le terminal se verrouille 60 secondes ; chaque erreur est ralentie d'une seconde ;
- le fichier appartient à `rg2w`, droits `0600`, et n'est **pas** inclus dans les sauvegardes faites depuis la page.

```bash
sudo python3 tools/deploy.py --random-terminal-password   # active, affiche le mot de passe une fois
sudo python3 tools/deploy.py --set-terminal-password      # active, vous tapez le mot de passe
sudo python3 tools/deploy.py --disable-terminal           # désactive
```

Limites à connaître :

- le trafic est en **HTTP non chiffré** : le mot de passe et les commandes passent en clair sur le réseau ; n'activez le
  terminal que sur un réseau de confiance, et désactivez-le quand vous n'en avez plus besoin ;
- la protection contre les essais répétés est en mémoire (elle repart de zéro au redémarrage du service) ;
- le mot de passe saisi dans la page reste dans le champ tant que la page est ouverte.

Jusqu'à la préparation de ce dépôt, ce mot de passe était **écrit en dur dans le code et dans la page** ; le nouveau
fonctionnement n'a pas encore été essayé sur la guitare elle-même (il est couvert par les tests automatiques).

## Le WiFi

- La page **ne reçoit plus le mot de passe WiFi** : elle sait seulement qu'il y en a un (champ vide = on garde l'actuel).
  Avant, le serveur renvoyait le mot de passe en clair et la page l'affichait.
- `/boot/firmware/wifi.txt` contient le mot de passe en clair (c'est un fichier texte sur la partition de démarrage,
  lisible par tout programme de la guitare et par quiconque a la carte SD).
- Le service WiFi n'écrit jamais ce mot de passe dans son journal, et ses profils NetworkManager restent en mémoire.

## Les sauvegardes faites depuis la page

*Réglages → Backup → + Create backup* produit `/home/rg2w/Backup_JJ_MM_AA_HHhMM.tar.gz`. Elle contient, entre autres :
`/boot/firmware/wifi.txt`, le dossier des profils NetworkManager « dorés » (`/etc/NetworkManager/system-connections-golden/`,
s'il existe), `/etc/sudoers.d/`, vos presets et vos statistiques d'utilisation.

> **Ne publiez jamais une sauvegarde** (dépôt GitHub public, forum, message). Elle contient le mot de passe de votre
> WiFi. Si cela arrive : changez ce mot de passe tout de suite sur votre box, puis mettez la guitare à jour.

Les sauvegardes sont téléchargeables par toute personne qui peut joindre la page (même remarque que ci-dessus).
Elles ne contiennent pas le mot de passe du terminal.

## Droits `sudo`

Les fichiers de `src/etc/sudoers.d/` listent ce dont les programmes ont besoin :

| Fichier | Règle | Pourquoi |
|---|---|---|
| `guitarfx-shutdown` | `shutdown`, `reboot`, `modprobe` sans mot de passe | extinction depuis le bouton / la page ; rechargement du pilote WM8960 |
| `guitarfx-backup` | `tar`, `rm`, `chown` sans mot de passe | créer / supprimer les sauvegardes et enregistrements |
| `guitarfx-cpu` | `tee` sur le gouverneur CPU | mode « performance » au démarrage |

Ces règles sont larges : `tar`, `rm` et `chown` lancés en `root` peuvent modifier n'importe quel fichier. Le service WiFi est
relancé par la page avec `sudo systemctl restart guitarfx-wifi`, ce qui suppose que `rg2w` ait déjà un `sudo` plus large
(c'est le cas de la guitare d'origine). `tools/deploy.py` vérifie chaque fichier avec `visudo -c` avant de l'installer.

Le service `guitarfx-wifi` tourne en `root` (il pilote NetworkManager, `rfkill` et `iw`) ; il ne lit que
`/boot/firmware/wifi.txt` et n'ouvre aucun port réseau.

## Avant de publier ou de partager quoi que ce soit

Ne mettez **jamais** dans un dépôt public : `wifi.txt`, un `*.nmconnection`, une sauvegarde `Backup_*.tar.gz`, le fichier
`terminal_password`, ni `stats.json` (historique d'utilisation). Le `.gitignore` de ce dépôt les exclut.

## Signaler un problème de sécurité

Ouvrez une *issue* en décrivant le problème **sans y mettre de mot de passe ni de secret**.
