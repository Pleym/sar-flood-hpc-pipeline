# Suivi des crues du Calaisis sur ROMEO

[Atlas 3D interactif](resultats/atlas.html) · [Rapport de monitoring Dask](resultats/monitoring.html) · [Aperçu statique](resultats/calais_3d.png) · [Chronique en hectares](resultats/atlas_local/chronique.csv)

Sur une emprise de 1,80° à 2,04° E et 50,84° à 50,98° N, le catalogue CDSE contient 13 passages Sentinel-1 en orbite descendante 110 entre septembre 2023 et janvier 2024. Douze passages disposent de deux bandes RTC VV/VH sur Planetary Computer. Le passage du 30 janvier figure dans l’inventaire sans produit RTC correspondant. Quatre acquisitions de septembre et octobre établissent l’état de référence. Les huit suivantes constituent le rejeu. La grille EPSG:32631 à 10 m est commune à tous les passages.

## Comparer les détecteurs dans l’atlas

Le sélecteur affiche le U-Net temporel ou les arbres enrichis d’une variable U-Net. Le 7 novembre, activer « Erreurs de validation » pour examiner les prédictions des secteurs tenus à part. Le vert représente les accords avec EMS, l’orange les détections hors contours et le violet les inondations manquées. [Comparaison cartographique](resultats/temporel/comparaison.png)

Le réseau temporel reprend le U-Net pré-entraîné sur Sen1Floods11 et ajuste tous ses poids sur la segmentation de crue. Les entrées sont VV, VH et, pour chaque polarisation, la variation en dB par rapport à la médiane des quatre acquisitions pré-crue. Le contrôle mono-date utilise la même initialisation pré-entraînée, les mêmes échantillons et le même budget d’entraînement. Les deux nouveaux canaux ont des poids initiaux nuls. Chaque ajustement utilise 240 mises à jour sur des lots de 16 fenêtres de 96 × 96 pixels, dont six tirées parmi les fenêtres contenant au moins 60 pixels EMS. La taille de fenêtre, le nombre de mises à jour et le seuil de décision de 0,5 ont été fixés avant l’essai. Les zones frontières sont exclues de l’apprentissage sur 500 m autour de chaque secteur.

| Sur les quatre secteurs de Calais | Précision | Rappel | IoU |
|---|---:|---:|---:|
| U-Net mono-date ajusté | 38,3 % | 18,6 % | 14,3 % |
| U-Net temporel ajusté | 50,3 % | 64,1 % | 39,3 % |
| Arbres et canal U-Net initial | 34,9 % | 73,8 % | 31,0 % |

Le rejeu des huit dates utilise un réseau final réajusté sur toute l’annotation du 7 novembre. Les sorties par date contiennent ses détections binaires. Les surfaces des autres dates restent à valider. Les scores de validation du 7 novembre proviennent des quatre réseaux ajustés en excluant à tour de rôle une bande entière. [Effectifs et scores par bande](resultats/temporel/validation.json)

**Test extérieur à poids figés.** La grille de 17,11 km de large est translatée de 18 km vers l’est, avec un espace de 890 m entre les emprises. Le test utilise les polygones originaux de l’archive EMS, l’intersection avec la zone analysée, les deux polarisations et les mêmes dates. Aucune annotation du rectangle extérieur ne sert à régler le détecteur. Sur 37 823 pixels EMS, le réseau retrouve 210 pixels, et les arbres 11 997. L’IoU est respectivement de 0,55 % et 26,7 %. Le VV baisse bien dans les contours EMS externes (médiane de −4,66 dB avec la fenêtre de 5 pixels, contre −3,50 dB à Calais). Cette vérification ne permet pas d’attribuer l’échec à une cause unique. Les deux secteurs appartiennent à la même crue. Une validation indépendante sur une autre crue reste ouverte. [Diagnostic et comparaison extérieure](resultats/temporel/diagnostic_externe.json)

Pour reproduire après la V2, exécuter `preparer_cible.py` sur CPU, soumettre `temporel.sbatch`, puis exécuter `export_temporel.py` sur CPU et `bash externe.sh` depuis le login. Les nouveaux exports sont dans `/scratch_p/$USER/sar-flood/reseau_temporel`. Pour régénérer l’interface, copier son dossier `export` et ses JSON dans `resultats/temporel`, puis exécuter `rapports.py`. La planche de comparaison se régénère avec `comparer_cartes.py`.

## Apprentissage initial et transfert

Un U-Net de deux niveaux apprend à segmenter l’eau dans les bandes VV/VH de Sen1Floods11. Entraînement sur 252 tuiles avec des extraits aléatoires de 256 pixels, sélection des poids sur 89 tuiles de validation par IoU agrégée, 18 époques et graine 42. Test sur 90 tuiles et évaluation géographique séparée sur 15 tuiles boliviennes. Les annotations invalides sont exclues.

| Classe eau | IoU sur les pixels cumulés | IoU moyenne des tuiles à union non vide | F1 sur les pixels cumulés |
|---|---:|---:|---:|
| Test public | 63,9 % | 36,4 % | 78,0 % |
| Bolivie | 63,2 % | 37,4 % | 77,4 % |

Les grandes surfaces d’eau ont davantage de poids dans le score cumulé. Comparer au préalable les agrégations, les classes et les découpages pour situer les résultats par rapport à un article. [Publication Sen1Floods11](https://openaccess.thecvf.com/content_CVPRW_2020/html/w11/Bonafilia_Sen1Floods11_A_Georeferenced_Dataset_to_Train_and_Test_Deep_Learning_CVPRW_2020_paper.html)

À Calais, soustraire l’eau habituelle des prédictions du réseau transféré donne 1,4 % d’IoU face à la crue EMS du 7 novembre. Pour adapter la détection, un modèle à arbres (gradient boosting) utilise le VV/VH local à deux tailles de fenêtres (5 et 15 pixels), leur différence par rapport aux quatre références et la fraction d’eau détectée par le réseau dans un voisinage de 15 pixels. Une seconde exécution garde les mêmes secteurs, échantillons et paramètres puis retire le canal U-Net. L’IoU passe de 31,02 % avec ce canal à 31,12 % sans lui. Le gain local provient essentiellement de la comparaison radar multi-date et de l’adaptation supervisée.

| Crue de Calais, même emprise d’évaluation | Précision | Rappel | IoU |
|---|---:|---:|---:|
| Référence VV locale V1 | 39,3 % | 39,9 % | 24,7 % |
| U-Net transféré avec retrait de l’eau habituelle | 8,3 % | 1,6 % | 1,4 % |
| Arbres, variables radar seules | 34,9 % | 74,4 % | 31,1 % |
| Arbres, variables radar et U-Net | 34,9 % | 73,8 % | 31,0 % |

Le protocole d’adaptation retire une bande géographique et une marge de 500 m à chaque apprentissage. La référence locale est le produit Copernicus EMSR706 AOI01 FEP. Les secteurs appartiennent au même événement, déjà examiné durant le développement. La chaîne requiert encore une validation sur une deuxième crue indépendante. La carte de validation classe les pixels en fond (0), détection dans EMS (1), détection hors contours (2), inondation EMS manquée (3) et NoData (255).

Pour le rejeu, le modèle est réajusté sur tous les secteurs du 7 novembre. Les huit cartes utilisent ce même modèle. Les surfaces sont mesurées sur la grille projetée en exigeant des données valides. Apparition, persistance et retrait sont calculés sur la couverture valide commune à deux dates. Chaque cellule de la scène 3D résume 100 pixels source de 10 m. La forte étendue détectée au 18 janvier mérite une référence indépendante. Le relief est extrait du modèle de surface Copernicus GLO-30. Aucune profondeur d’eau n’est estimée. [Source du relief et attribution](https://registry.opendata.aws/copernicus-dem/)

## Monitoring technique

Chaque allocation Slurm démarre un scheduler Dask et un worker à deux threads par nœud. Les traces du scheduler et des workers sont conservées sur ROMEO dans le répertoire du job. Le rapport autonome utilise le flux des tâches de Dask, les mesures de durée côté client et le pic RSS de chaque processus worker. La comparaison porte précisément sur la lecture VV/VH de 192 fenêtres et le contrôle de leurs valeurs sur scratch. Une passe de chauffe précède cinq répétitions. Le rapport vérifie que le nombre de valeurs valides et la somme VV de chaque fenêtre concordent entre configurations. Le traitement a examiné 32 481 624 pixels-dates valides.

Une configuration à quatre nœuds traite le lot en 0,300 s médiane contre 1,172 s sur un seul nœud. Ce volume tient largement en cache. La mise en file, la préparation et le démarrage dépassent le temps de ce calcul court. Utiliser un seul nœud reste raisonnable pour une exécution isolée. Le benchmark d’inférence GPU dans evaluation.json porte sur 40 passages de tuiles en mémoire (dix répétitions des mêmes quatre tuiles), après chauffe, sur un NVIDIA GH200 120 Go et sur trois threads CPU ARM du même serveur.

## Rejouer sur ROMEO

Scripts dans ~/sar-flood/suivi et données dans /scratch_p/$USER/sar-flood. La V1 fournit la grille GeoTIFF et les trois vecteurs EMS reprojetés. Le script d’adaptation lit sa carte de validation pour reconstruire le masque EMS et l’emprise identiques à la V1. Aucun GeoTIFF brut, identifiant privé ou jeton de stockage n’est nécessaire dans le dépôt local.

1. Depuis le répertoire des scripts, lancer `bash lancer.sh` pour inventorier les dates, extraire les RTC et réaliser les essais Dask. Les fichiers déjà extraits sont réutilisés.
2. Préparer Sen1Floods11 avec `sen1.py` sur CPU et lancer `sbatch gpu_env.sbatch` pour l’environnement ARM isolé. Exécuter `export_db.py` sur CPU pour convertir les puissances RTC en dB.
3. Lancer `sbatch entrainer.sbatch`. Le modèle sauvegardé correspond à l’époque ayant la meilleure IoU sur validation. Le job calcule aussi les scores et les masques d’eau de Calais.
4. Exécuter `atlas_donnees.py` pour le transfert direct puis `adaptation.py` avec scikit-learn sur CPU (quatre threads). Exécuter `atlas_donnees.py --adapte` pour les GeoTIFF et le rejeu final.
5. Les données de présentation sont dans resultats/. Pour les régénérer localement depuis ces données, exécuter `python3 rapports.py` et `python3 planche.py`. Ouvrir les deux fichiers HTML dans un navigateur. L’atlas incorpore ses données 3D et fonctionne hors connexion. Conserver les autres fichiers du dossier pour suivre les liens vers les résultats.

Environnement utilisé : Python 3.12.5, Rasterio 1.5.2, GDAL 3.12.2, Dask et Distributed 2026.11.0, scikit-learn 1.9.1, PyTorch ARM 2.7.1+cu128. Les résultats supervisés et les métriques par secteur sont conservés dans les JSON à côté de l’atlas.
