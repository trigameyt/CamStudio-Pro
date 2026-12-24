# CamStudio Pro 2.0.0-alpha.1 — multicaméra

Cette branche est une préversion Windows basée sur la V1. Le client Android V1 reste compatible.
La version stable et ses données ne sont pas remplacées.

## Démarrage sous Windows
1. Installer Python 3.12 (64 bits recommandé).
2. Dans le dossier `windows`, créer un environnement avec `python -m venv .venv`.
3. Installer : `.venv\Scripts\python.exe -m pip install -r requirements.txt`.
4. Démarrer `windows\Demarrer-V2.cmd` ou `.venv\Scripts\python.exe app.py` depuis `windows`.

## Gestion des sources
- Dans **Connexions**, cliquer sur **Détecter les webcams** (énumération DirectShow sans ouvrir la caméra).
- Sélectionner la Brio 500 dans USB A puis choisir un format demandé et cliquer **Ouvrir**.
- Ajouter une webcam différente en USB B si disponible.
- Pour le téléphone, utiliser l'ancien appairage Android Wi-Fi/USB dans la même page.
- Choisir la source principale et secondaire, puis plein écran, côte à côte ou incrustation.
- Le retour vidéo, les filtres, les scènes, les photos, la vidéo et la webcam virtuelle utilisent la composition commune.
- Fermer une source la libère indépendamment des autres. Une source absente est noire en composition. Si plus aucune source sélectionnée n'est disponible, l'aperçu est vidé, l'enregistrement est mis en pause et la webcam virtuelle arrêtée.
- Les réglages du pilote ouvrent la boîte de dialogue DirectShow si le pilote la fournit. Les contrôles matériels Logitech propriétaires ne sont pas encore intégrés.

Les formats sont des demandes au pilote : les dimensions et FPS réellement reçus sont affichés.
Les sorties gardent les limites de la V1 (30 FPS jusqu'à 1080p ; 12 FPS en 1440p).
Une entrée à 60 FPS ne garantit donc pas une sortie à 60 FPS.

## Données
Paramètres et scènes : `%APPDATA%\CamStudioProV2`.
Préférences : dossier V2 distinct sous LOCALAPPDATA.
Enregistrements : `%USERPROFILE%\Videos\CamStudioProV2`.
Pas d'audio, de réseau supplémentaire ou de cloud. Les webcams USB ne s'ouvrent jamais au démarrage.
Les nouveaux libellés sont FR/EN ; les autres langues conservent leur interface V1 avec repli anglais.

## Vérification
- Tests automatisés multicaméra : couleurs synthétiques, changement de source, composition, fermeture du pilote simulé, transmission au traitement de sortie et disparition d'une source.
- Tests V1 : navigation, 12 langues, appairage, sécurité, autosauvegarde, singleton, scènes et cadence de l'aperçu.

À valider sur une vraie Brio 500 : ouverture 1080p/30, demande 720p/60, réouverture après débranchement, disponibilité des réglages matériels, simultanéité avec le téléphone ainsi que sortie Discord/OBS et enregistrement réel. Aucun de ces essais matériels n'est déclaré réussi sans caméra connectée.

Suite V2 : contrôles matériels par caméra, sauvegarde des dispositions multicaméra par scène, transitions entre sources, auto-cadrage, amélioration de la cadence de sortie et paquet Windows.

### Essai matériel Brio 500 (24 décembre 2026)
- Détection DirectShow par nom : réussie.
- 1920 × 1080 demandé à 30 FPS : résolution réelle correcte, cadence mesurée environ 5 FPS.
- 1280 × 720 demandé à 60 FPS : résolution réelle correcte, cadence mesurée environ 10 FPS.
- Fermeture du pilote et réouverture à l'autre format : réussies.
- La cadence reste un blocage avant validation. La comparaison des backends n'a pas abouti ; ne pas conclure que la caméra elle-même est défectueuse.
- Aucun enregistrement ni transfert de trame pendant ces essais.

### Diagnostic de la cadence
Le pilote Brio 500 annonce YUY2 limité à 5 FPS en 1080p et 10 FPS en 720p. OpenCV repassait à YUY2 lorsqu'il modifiait les dimensions après avoir demandé MJPEG. Le correctif règle les dimensions et la fréquence avant de demander MJPG en dernier, et affiche le codec négocié. Un essai DirectShow indépendant a livré 30 FPS en 1080p MJPEG. Les essais avant désactivation du HDR livraient seulement 30 FPS en 720p alors que 60 FPS étaient demandés ; la cause de cette seconde limitation restait à confirmer.

Après installation de Logi Tune et désactivation du HDR par l'utilisateur, les formats annoncés par DirectShow ont changé : YUY2 accepte désormais 1080p/30 et 720p/60, sans MJPEG exposé lors de cet essai. FFmpeg a reçu 180 images en environ 3 secondes en 720p. Le worker CamStudio corrigé a ensuite mesuré 30,0 FPS en 1080p et 59,7 FPS en 720p (échantillonnage externe de la dernière image : 57,2 FPS). Les deux résolutions et la libération du pilote sont confirmées. Le HDR désactivé est le réglage constaté après correction ; la V2 ne modifie pas automatiquement les réglages matériels. La sortie virtuelle reste limitée à 30 FPS en 720p/1080p dans cette alpha.
