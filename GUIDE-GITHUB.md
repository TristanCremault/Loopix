# Mettre Loopix sur GitHub (dépôt, installeur, site de téléchargement)

Tout est déjà préparé dans ce dossier. Il reste à créer le dépôt et à activer deux réglages.

## 1. Créer le dépôt
1. Sur github.com : **New repository**. Nom : `Loopix`.
   Choisis **Public** : les pages GitHub gratuites et les téléchargements sans connexion en ont besoin.
2. Ne coche ni README ni .gitignore (il y en a déjà).
3. Dans le dossier du projet, dans une invite de commandes :
```
git init
git add .
git commit -m "Loopix 0.13.0"
git branch -M main
git remote add origin https://github.com/TristanCremault/Loopix.git
git push -u origin main
```

## 2. Activer le site (à faire AVANT le premier push si possible)
Sur GitHub : **Settings → Pages → Build and deployment → Source : GitHub Actions**.
Puis onglet **Actions** : le workflow « Site » se lance (ou relance-le avec *Run workflow*).
L'adresse apparaît dans Settings → Pages, de la forme `https://tristancremault.github.io/Loopix/`.
Le nom du dépôt est mis dans le site automatiquement, rien à modifier à la main.

## 3. Publier une version (l'installeur)
1. Mets le numéro voulu dans `package.json` (champ `version`).
2. Envoie le changement, puis crée le tag correspondant (le tag doit être `v` + la version) :
```
git add .
git commit -m "Version 0.13.0"
git push
git tag v0.13.0
git push origin v0.13.0
```
3. L'onglet **Actions** construit l'installeur sur un serveur Windows (compte environ 5 à 10 minutes),
   puis crée la version dans **Releases** avec `Loopix-Setup.exe` et `SHA256.txt`.
4. Le bouton du site pointe vers `releases/latest/download/Loopix-Setup.exe` : il prend toujours la dernière version,
   et le site affiche le numéro, la taille et la date tout seul.

Pour tester la construction sans rien publier : **Actions → Release → Run workflow**.
L'installeur est alors récupérable dans les « Artifacts » de l'exécution.

## 4. Mettre à jour le site
Modifie les fichiers de `site/` (textes, captures dans `site/assets/screens/`), puis `git push` : le site se republie seul.
Les captures montrent le design actuel : à refaire quand l'interface changera.

## À savoir
- **Avertissement Windows (SmartScreen)** : l'installeur n'est pas signé. C'est expliqué dans la FAQ du site.
- **Licence** : aucun fichier `LICENSE` n'est fourni. Sans licence, personne n'a le droit de réutiliser ton code.
  À toi de choisir (MIT si tu es d'accord pour qu'on le réutilise librement) : GitHub propose les modèles via *Add file → Create new file → nom `LICENSE`*.
- **Windows seulement** : le serveur de construction et l'appli sont prévus pour Windows.
