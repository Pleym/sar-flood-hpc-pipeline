# Cartographie de la crue du Calaisis par radar

![Détection et validation géographique](resultats/carte_calais.png)

## Question

Dans quelle mesure deux images radar Sentinel-1 permettent-elles de retrouver les inondations cartographiées par Copernicus EMS le 7 novembre 2023 ?

## Données et méthode

Les deux acquisitions VV des 26 octobre et 7 novembre sont issues de la collection SENTINEL1_GRD via openEO CDSE, orbite relative 110. Les GeoTIFF d'entrée contiennent des intensités linéaires positives sur une même grille UTM 31N à 10 m. Le script vérifie l'identité des grilles. Les trois fichiers GeoJSON doivent être projetés sur cette grille. L'évaluation est limitée à l'intersection de la zone d'étude et de l'empreinte EMS, après retrait des exclusions EMS et des pixels invalides.

La référence provient des polygones « Flooded area » du produit EMSR706 AOI01 FEP. Le masque utilise le centre du pixel. Le produit EMS exploite le même passage Sentinel-1 que l'image de novembre. Les scores mesurent l'accord avec cette interprétation de la scène. [Chronologie Copernicus](https://storymaps.arcgis.com/stories/17f145609f354a2187c0642c96d6fb34)

Le traitement moyenne la puissance linéaire sur 5 × 5 pixels (50 × 50 m) avant conversion en décibels pour atténuer le chatoiement radar. Il recherche une baisse du VV entre les deux dates et un signal faible pendant la crue. La moyenne peut effacer des zones étroites. Les fenêtres incomplètes sont exclues des deux méthodes.

## Validation

Quatre bandes successives d'ouest en est sont évaluées à tour de rôle. Les seuils maximisant l'IoU sont choisis sur les trois autres bandes, en écartant 500 m autour du secteur évalué. Les seuils de variation vont de −20 à 0 dB et ceux de novembre de −26 à −10 dB par pas de 1 dB. La référence de comparaison applique un seuil de variation aux pixels bruts, réglé avec le même protocole. Les scores agrégés sont calculés sur les effectifs cumulés des quatre secteurs.

| Méthode | Précision | Rappel | IoU | F1 |
|---|---:|---:|---:|---:|
| Seuil sur variation brute | 15,6 % | 27,1 % | 11,0 % | 19,8 % |
| VV local, deux conditions | 39,3 % | 39,9 % | 24,7 % | 39,6 % |

2 683 659 pixels évalués, dont 35 054 inondés selon EMS. La seconde méthode retrouve 13 976 de ces pixels, en manque 21 078 et en détecte 21 586 hors contours. L'IoU varie de 16,4 à 32,4 % suivant le secteur. Ces résultats concernent un seul événement. La carte finale utilise les seuils ajustés sur l'ensemble des données (variation ≤ −4 dB et VV de novembre ≤ −18 dB). Elle couvre 341,59 ha détectés. La carte d'accord est produite à partir des prédictions en validation géographique.

## Reproduire sur ROMEO

Les deux GeoTIFF VV se téléchargent avec `python telecharger.py "$SAR_FLOOD_ROOT/calais-vv"` (identifiants CDSE dans `.env`, voir `.env.example`). Les trois GeoJSON EMS proviennent de l'archive EMSR706.

Depuis le répertoire des scripts sur ROMEO, lancer `sbatch romeo.sbatch`. Le job utilise un CPU et l'environnement Python du projet avec NumPy et Rasterio. Les entrées préparées sont dans `/scratch_p/$USER/sar-flood/calais-vv` et les sorties dans son sous-répertoire `resultats_v1`. Pour exécuter ailleurs, lancer `python cartographier.py DOSSIER_ENTREES DOSSIER_SORTIES`. Les noms des fichiers d'entrée sont ceux du projet Calais. La planche locale se régénère avec `python apercu.py` (Pillow avec prise en charge des tailles de police par défaut), les GeoTIFF étant placés dans `resultats/` à côté du script.

| Fichier | Contenu |
|---|---|
| inondation_calais.tif | 1 pour les pixels détectés, 0 pour les autres pixels analysés |
| accord_EMS_validation.tif | 0 pour le fond en accord, 1 pour une détection dans EMS, 2 pour une détection hors contours, 3 pour une inondation EMS manquée |
| validation.csv | Effectifs, scores et seuils pour chaque méthode et secteur |

Les deux rasters utilisent 255 comme valeur NoData. Ils peuvent être ouverts dans ArcGIS Pro ou QGIS.
