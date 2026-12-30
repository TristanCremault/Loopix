# Loopix

Auto Clicker + Anti-AFK + Parcours Auto (Electron + Python).

## Télécharger
Prends l'installeur `Loopix-Setup.exe` dans la [dernière version](../../releases/latest) (Windows 10 et 11, 64 bits).
L'empreinte SHA-256 est publiée à côté, dans `SHA256.txt`.

## Lancer en développement
```
pip install -r python/requirements.txt
npm install
npm start
```

## Construire l'installeur Windows
Double-clique sur `build.bat` (ou lance-le dans l'invite de commandes).
Résultat : `release\Loopix-Setup.exe`

Prérequis : Python et Node.js dans le PATH, connexion internet (téléchargement d'electron-builder).
Si l'étape 4 échoue avec « Cannot create symbolic link » : active le mode développeur de Windows
(Paramètres > Système > Pour les développeurs) ou lance l'invite de commandes en administrateur.

## Structure
- `electron/`  fenêtre et interface (accueil, Auto Clicker, Anti-AFK, Parcours Auto)
- `python/`    backend local (Flask + pynput) : `repeater.py` (Auto Clicker, Anti-AFK), `pathplayer.py` (Parcours Auto), `rawinput.py` (souris brute pour le mode caméra)
- `assets/`    logo, icônes
- `site/`      site de téléchargement (GitHub Pages)
- `.github/workflows/` construction automatique de l'installeur (`release.yml`) et publication du site (`pages.yml`)

## Raccourcis par défaut (modifiables, ils sont retenus d'un lancement à l'autre)
- F6 : démarrer / arrêter l'Auto Clicker
- F7 : démarrer / arrêter l'Anti-AFK
- F8 : démarrer / arrêter le Parcours Auto
- F9 : terminer l'enregistrement d'un tracé

## Données enregistrées
Dans `%APPDATA%\Loopix` : `settings.json` (touches et réglages) et `path.json` (le tracé du Parcours Auto).

## Modes d'envoi (Auto Clicker et Anti-AFK, quand une fenêtre est choisie)
- **Quand la fenêtre est au premier plan** : fiable, vrai clavier / vraie souris.
- **Directement dans la fenêtre, même cachée** : expérimental. Beaucoup de jeux (dont Roblox) l'ignorent.
- **Brièvement devant, puis retour** : Loopix met la fenêtre devant une fraction de seconde, envoie la touche, puis rend la main.
  Il attend une pause de 1,5 s dans ton activité, vérifie que la fenêtre est vraiment devant avant d'envoyer,
  et demande un intervalle d'au moins 5 s. Touches uniquement (pas les clics).

## Parcours Auto : mode caméra
Par défaut, un tracé rejoue des **positions d'écran**. Les jeux comme Roblox lisent des **mouvements relatifs**
(de combien la souris bouge) pour la caméra. Avec « Mode caméra (pour les jeux) » coché au moment d'enregistrer,
Loopix enregistre ces mouvements relatifs (Raw Input de Windows) et les rejoue de la même façon.
Maintiens le clic droit pendant que tu tournes la caméra. L'arrêt « si je bouge la souris » n'existe pas dans ce mode : utilise F8.

## Parcours Auto : touches du clavier et caméra
- **Enregistrer aussi les touches du clavier** : les appuis et relâchements (Z pour avancer, flèches ← → pour tourner la caméra dans Roblox)
  sont enregistrés dans le tracé avec leur temps, puis rejoués. Les touches de Loopix (F8, F9...) ne sont jamais enregistrées.
  Une touche enfoncée est toujours relâchée à l'arrêt.
- **Méthode pour envoyer la caméra** (mode caméra) : standard (mouvement relatif), progressive (petits pas, avec délai)
  ou absolue (positions d'écran). **Tester la caméra** fait trois balayages (droite, gauche, haut), un par méthode.
- L'arrêt « si je bouge la souris » est vérifié toutes les 50 ms, y compris pendant les pauses du tracé.

## Choix de la fenêtre ciblée
- La liste ne montre que les vraies fenêtres d'applications (pas les boîtes de dialogue ni les fenêtres techniques de Windows). Une recherche est disponible en haut de la liste, et elle se remet à jour à chaque ouverture.
- **Masquer** retire une appli (par nom de programme) des suggestions, sur les trois outils. **Afficher les applis masquées** en bas de la liste les fait réapparaître (en grisé) pour les **Réafficher**.
- La liste des applis masquées est enregistrée dans `settings.json`.
