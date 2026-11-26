# Simulation hydraulique autour de Fréthun

[Ouvrir le simulateur](resultats/simulation.html) · [Plan du Calaisis](resultats/plan_calais_2d.png) · [Comparaison départ / trois heures](resultats/evolution.png)

## Entrées

La prédiction binaire du U-Net temporel du 7 novembre 2023 (maille de 10 m) est agrégée par blocs de quatre pixels. La fraction détectée initialise un stock correspondant à 5 cm sur la surface détectée, soit une hauteur moyenne comprise entre 0 et 5 cm sur chaque maille de 20 m. Dans le secteur simulé, 97,39 ha détectés correspondent ainsi à 48 695 m³ supposés au départ. Une maille partiellement occupée peut dépasser le seuil d'affichage de 1 cm et compter pour toute sa surface. La surface affichée à t=0 est donc de 107,76 ha.

Le terrain utilise les valeurs numériques du WMS IGN RGE ALTI (couche ELEVATION.ELEVATIONGRIDCOVERAGE.HIGHRES, sortie float32, projection EPSG:32631). La grille est alignée avec le radar. Les deux dernières bordures impaires de la grille radar sont tronquées selon les besoins du regroupement. Le rectangle de 4,8 km de côté est centré sur la plus forte densité de détections dans une fenêtre de 820 m. Le plan général situe ce rectangle par rapport aux centres communaux de l'API Découpage administratif. L'ombrage et les courbes renforcent le relief sur la carte ; le solveur utilise les altitudes en mètres sans exagération. Sources : [IGN](https://geoservices.ign.fr/rgealti) et [Découpage administratif](https://geo.api.gouv.fr/decoupage-administratif/communes).

## Scénarios et hypothèses

Le modèle d'inertie locale discrétise la continuité sur 240 × 240 cellules et le débit par unité de largeur sur leurs faces. Il utilise la pente de surface libre, une friction de Manning uniforme (0,05 s/m^(1/3)), un pas borné par la profondeur, un traitement sec/mouillé et un limiteur de flux conservatif. La hauteur d'échange repose sur le niveau de surface le plus élevé moins la plus haute des deux altitudes de fond. Les trois scénarios injectent 0, 2 ou 6 m³/s pendant 90 minutes, en répartissant cet apport sur les cellules initiales au prorata de leur fraction détectée. Le calcul se poursuit jusqu'à 3 h avec des bords fermés. Les sorties sont espacées de 15 minutes. [Bates, Horritt et Fewtrell, 2010](https://research-information.bris.ac.uk/en/publications/a-simple-inertial-formulation-of-the-shallow-water-equations-for-/)

Le U-Net fournit une condition spatiale initiale. Les erreurs de sa segmentation influencent directement la localisation et le volume de départ. Cette étude de scénarios exclut les réseaux enterrés, la gestion des pompes et des vannes, la bathymétrie détaillée, les échanges avec la mer, la pluie et l'infiltration. Des obstacles plus étroits que 20 m peuvent disparaître. Les profondeurs n'ont pas été calibrées ou validées avec des hauteurs mesurées.

| Apport | Volume injecté | Volume final | Surface finale ≥ 1 cm |
|---:|---:|---:|---:|
| 0 m³/s | 0 m³ | 48 695 m³ | 69,48 ha |
| 2 m³/s | 10 800 m³ | 59 495 m³ | 77,72 ha |
| 6 m³/s | 32 400 m³ | 81 095 m³ | 92,36 ha |

## Contrôles et reproduction

Les tests du solveur portent sur un lac au repos sur fond incliné, un front avançant sur sol sec, une digue synthétique et la conservation du volume. L'écart absolu de bilan est inférieur à 0,000001 m³ sur les instantanés archivés des trois scénarios. Pour l'apport de 2 m³/s, le passage du pas maximal de 4 à 2 secondes modifie la surface finale de 0,08 ha et la hauteur finale d'au plus 4,7 mm par cellule. Ces contrôles portent sur le calcul numérique.

Depuis ~/sar-flood/hydraulique sur ROMEO, exécuter terrain.py avec l'environnement ml-cpu du projet, compiler simuler.cpp en C++17 optimisé avec g++ et placer le binaire simuler dans /scratch_p/$USER/sar-flood/hydraulique. Exécuter le binaire avec --test, puis soumettre scenarios.sbatch. Une fois le tableau Slurm terminé, exporter.py crée les rasters géoréférencés. Localement, cartes.py lit resultats/couches.npz et resultats/simulation.json et génère le plan et l'interface HTML avec NumPy, contourpy et Pillow.

Chacun des trois GeoTIFF hauteur_q*.tif contient treize bandes float32 en mètres, de t=0 à t=3 h. L'interface utilise un encodage en millimètres avec un seuil visible de 1 cm. Cliquer sur la carte déplace la coupe et affiche l'altitude du sol, la profondeur calculée et la fraction U-Net initiale de la maille.
