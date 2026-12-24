# CamStudio Pro 2.0.0-alpha.2 — multicaméra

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
La sortie 720p / 60 FPS est disponible depuis alpha.2. Les modes 1080p restent à 30 FPS et 1440p à 12 FPS. Le débit réel dépend de la source, des filtres et de la charge machine.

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

Après installation de Logi Tune et désactivation du HDR par l'utilisateur, les formats annoncés par DirectShow ont changé : YUY2 accepte désormais 1080p/30 et 720p/60, sans MJPEG exposé lors de cet essai. FFmpeg a reçu 180 images en environ 3 secondes en 720p. Le worker CamStudio corrigé a ensuite mesuré 30,0 FPS en 1080p et 59,7 FPS en 720p (échantillonnage externe de la dernière image : 57,2 FPS). Les deux résolutions et la libération du pilote sont confirmées. Le HDR désactivé est le réglage constaté après correction ; la V2 ne modifie pas automatiquement les réglages matériels. À ce stade (alpha.1), la sortie virtuelle restait limitée à 30 FPS en 720p/1080p.

### Alpha.2 — sortie 720p / 60 FPS (24 décembre 2026)
Dans **Connexions**, choisir 720p / 60 FPS pour la Brio et laisser le HDR désactivé.
Dans **Sorties**, sélectionner 720p / 60 FPS avant d'activer la webcam virtuelle.
Le périphérique Windows OBS Virtual Camera annonce alors 1280 × 720 à 60 FPS.

Un temporisateur précis et un tampon borné à deux images traitées maintiennent une cadence régulière,
sans accumulation de retard. Si la source est moins rapide, la dernière image peut être répétée.
Le diagnostic distingue les FPS envoyés des nouvelles images réellement traitées.
L'aperçu graphique conserve sa cadence réduite afin de privilégier la sortie.

Validation locale : Brio 500 à 59,7 FPS, 60,2 FPS envoyés par CamStudio et 57,0 nouvelles images/s
(mesure sur cinq secondes avec aperçu actif). FFmpeg a ouvert le périphérique OBS Virtual Camera
en NV12 1280 × 720 à 60 FPS et reçu 181 images sur environ 3 secondes. Aucun enregistrement
ou transfert des images pendant ces essais. Les filtres lourds ou les compositions multi-sources
peuvent réduire le nombre d'images distinctes ; la réception Discord effective dépend également du logiciel client.

Le mode 1440p porte désormais son débit réel de 12 FPS ; une configuration alpha.1 à l'ancien
libellé 1440p/60 est migrée automatiquement.
