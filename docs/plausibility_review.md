# SAR Flood HPC Pipeline: data plausibility and state of the art

Date: 2026-11-25 · Scope: every GeoTIFF, JSON and CSV under `*/resultats/`, checked against external references · Mode: read-only (no pipeline step re-run, no result file changed)

This document asks whether the numbers are physically plausible, and where they stand against current methods.

---

## 1. Summary

**The data are geometrically sound and internally consistent.** All layers share one grid, the detections are not shifted against the reference, and pixel counts agree across all five evaluations. No CRS or registration error was found.

**The low scores (IoU 25–39 %) mostly measure the reference and the single event, not the detectors.**
- The EMS polygons are radiometrically ambiguous. Inside them the median VV is −14.9 dB and the median ΔVV is −3.5 dB.
- The final U-Net, trained on all of the 7 Nov labels, reaches only 0.45 IoU on its own training data.

**The U-Net branch does not lead towards the state of the art; the validation chain is the project's real asset.** The U-Net memorised the 7 Nov scene. Published methods that generalise get there by training on many events, not by fine-tuning on one.

---

## 2. Geometry checks

![All layers on raw UTM 31N axes](plausibility_layers.png)

*Left: DEM (grey), EMS flood (blue), final U-Net on 7 Nov (red), hydraulic window (yellow), communes (green). Right: V1 agreement map. Axes in EPSG:32631 metres.*

| Check | Result |
|---|---|
| Common window | Every raster is EPSG:32631, 10 m (DEM 20 m), origin (415 500, 5 648 290). The README bbox 1.80–2.04° E, 50.84–50.98° N reprojects onto the raster bounds to within one cell. |
| Hand-checked point | Calais town hall (1.8535° E, 50.9513° N) lands in the town next to the port; DEM 3.3 m. |
| DEM range | −19.8 to 147 m. The only cells below −3 m (17) are in the Calais port basins. 67 % of the area lies below 5 m, as expected for the wateringues polders. |
| DEM vs 10 m grid | Same origin; the DEM drops only the last 10 m column (432 600 vs 432 610). No half-pixel shift. |
| Shift between detections and EMS | Each 7 Nov map shifted by ±5 px. V1 peaks at (0, 0). The U-Net and the trees peak at +1 px east, with a gain of only 0.3 and 0.15 IoU points: negligible. That both RTC-based detectors lean the same way hints at a slight offset in the Planetary Computer RTC warp. |
| Vectors | `communes_18janvier.geojson`: 31 valid polygons in EPSG:4326 (RFC 7946), overlaying the grid correctly. |

## 3. Consistency checks

| Check | Result |
|---|---|
| EMS pixels across evaluations | VP+FN = **35 054** in V1, the mono-date U-Net, the temporal U-Net, the trees and the radar-only ablation. |
| Valid-pixel masks | The atlas has 13 000 more valid pixels than V1. 96.5 % of them are in the 2-px border ring that V1's 5×5 window drops. Not a bug. |
| Hydraulic mass balance | 48 695 m³ conserved to about 1e-9 m³ without inflow. Inflow adds 1 800 and 5 400 m³ per 15 min, i.e. the stated 2 and 6 m³/s, for 90 min. |
| Hydraulic initial state | Minor: 97.39 ha initial (`init_ha`) against 107.76 ha wet at t0, from fractional 20 m cells (same volume, mean depth 4.5 cm). |
| Area ratios | Trees on 7 Nov: 729 ha ≈ 2.1 × EMS (350.5 ha), consistent with recall/precision = 0.738/0.349. |

## 4. Physical plausibility

### 4.1 The reference caps the scores

- The external diagnostic (`suivi/resultats/temporel/diagnostic_externe.json`) gives a median VV of **−14.9 dB** and a median ΔVV of **−3.5 dB** inside the EMS polygons at Calais.
- Open water in C-band VV is usually below about −18 dB, which is the V1 threshold. So more than half of the "flooded" pixels do not look like open water on 7 Nov. They are more likely flooded vegetation, saturated soil, or dry patches inside generalised polygons.
- Direct evidence, recomputed from the exported maps against the EMS mask:

| Map on 7 Nov | Detected | In-sample IoU | Precision | Recall |
|---|---:|---:|---:|---:|
| Final U-Net (trained on all 7 Nov labels) | 207.0 ha | 0.453 | 0.840 | 0.496 |
| Final trees | 729.4 ha | 0.340 | 0.376 | 0.782 |
| V1 final map | 341.6 ha | 0.253 | 0.409 | 0.399 |

- The reference is an AOI01 First Estimate Product (FEP), the quick, coarse first output of Copernicus EMS Rapid Mapping, drawn from the same Sentinel-1 pass.

### 4.2 The U-Net memorised the scene

- **Time series:** the U-Net goes 207 → 25.5 → 4.1 ha between 7 Nov, 19 Nov and 1 Dec. Over the same dates the trees go 729 → 607 → 234 ha, with 470 ha persisting into 19 Nov. The DG ECHO map of 22 Nov 2023 still reports an active flood.
- **Held-out sector:** IoU 0.55 %, although the flood signal there is *stronger* (median ΔVV −4.66 dB vs −3.50 dB at Calais). The failure is not a weaker signal.
- **Conclusion:** no amount of tuning on this single event will fix it.

### 4.3 18 January 2024 has a physical cause

ERA5 near Calais (Open-Meteo archive, 50.88° N 1.92° E):

| UTC | Air temperature | Soil temperature (0–7 cm) | Snow depth |
|---|---:|---:|---:|
| 16 Jan 06:00 | −2.7 °C | 0.3 °C | 0 |
| 17 Jan 18:00 | −0.7 °C | 0.0 °C | 1 cm |
| **18 Jan 06:00 (S1 pass 05:59)** | **+1.0 °C** | 0.5 °C | 1 cm |
| 18 Jan 11:00 (S2 pass 11:03) | +1.9 °C | 0.6 °C | 1 cm |

- Thin wet snow over a thawing surface after three nights of frost lowers C-band backscatter. This is a condition GFM flags in its advisory layer as a known source of false flood detections.
- The Sentinel-2 control was acquired 5 h later and warmer, so it can miss snow that has already melted.
- **Caveat:** ERA5 cells are about 25 km wide.
- By contrast, 7 Nov 2023 (+8.2 °C) and 6 Jan 2024 (+6.1 °C) had no snow.

### 4.4 6 January 2024 is a real signal

- The trees detect 591 ha on 6 Jan, matching the real early-January 2024 Pas-de-Calais flood (more than 2 000 homes damaged). The U-Net detects 29 ha.
- On dry dates the trees still flag 23 ha (26 Oct) and 25 ha (25 Dec), about 0.09 % of the area. Treat this as a false-alarm floor. 26 Oct is one of the reference dates, so that figure is partly circular.

## 5. State of the art

| Reference | Setting | Score |
|---|---|---|
| Copernicus GFM (operational) | CSI (= IoU), target ≥ 70 %, 12 large events | 2025: 10 of 12 between 72.7 and 89.1 % |
| Kuro Siwo (NeurIPS 2024) | Multi-temporal S1, UNet-ResNet50, unseen events | Flood F1 > 85 % (IoU ≈ 74 %) |
| Attentive U-Net, Sen1Floods11 | S1 VV/VH, water IoU | ≈ 67 % |
| **This project, Sen1Floods11 baseline** | S1 VV/VH, water IoU (pixel-aggregated) | **63.9 %**: on par |
| **This project, temporal U-Net at Calais** | 4-fold spatial CV, 1 event | IoU 39.3 % (F1 56.4 %) |
| **This project, trees, held-out sector** | Same flood, +18 km east | IoU 26.7 % |

The comparison is not like for like:
- Flooded pixels are only 1.3 % of the Calais scene, and the polygons are fragmented, which penalises IoU.
- The reference is a FEP, and there is a single event.
- Foundation-model scores near 90 % on Sen1Floods11 (TerraMind, Prithvi-EO-2.0, PANGAEA) are mostly **mIoU over two classes on Sentinel-2**. Do not put them next to the 63.9 % water IoU.

What the literature agrees on: deep models beat thresholds in distribution, and cross-event robustness comes from training on many events.

## 6. Recommended direction

| # | Action | Why |
|---|---|---|
| 1 | Stop tuning the U-Net on the Calais event | The data cannot fix it (§4.2) |
| 2 | Train and evaluate on Kuro Siwo, then apply the frozen model to Calais as the out-of-distribution test | Same input format as `suivi/` (pre-flood references + flood date); its test set holds unseen events. Stronger than one extra EMS event. |
| 3 | Add GFM-style advisory flags (ERA5 temperature and snow) and an exclusion mask (HAND, permanent low backscatter) | Turns 18 Jan from a failure into a demonstrated QA step (§4.3) |
| 4 | Validate the time series, not only 7 Nov: look for later EMSR706 delineation or monitoring products (18 products listed), and a January 2024 activation | Today only one date has a reference |
| 5 | Benchmark against the operational GFM product on the same dates, scored with CSI | The most direct state-of-the-art framing for EUMETSAT |
| 6 | Low priority: check the +1 px RTC offset (§2) | Gain ≤ 0.3 IoU points |

## 7. Not verified

- The raw EMS vectors are not in the repository. Whether the EMS AOI covers the whole held-out rectangle (`externe.json` counts all 2 706 802 pixels as valid) was not checked. Pixels outside the AOI would turn true floods into false positives.
- The exact FEP product title and the list of the 18 EMSR706 products were not confirmed on the EMS portal.
- ERA5 is a 0.25° reanalysis, not a station record. A Météo-France station (Calais–Marck) would settle §4.3.
- No pipeline step was re-run. In-sample scores and shift tests were recomputed from the exported GeoTIFFs only.

## Sources

- Copernicus EMS, [EMSR706 Rapid Mapping](https://mapping.emergency.copernicus.eu/activations/EMSR706)
- DG ECHO, [daily map, 22 Nov 2023](https://gdacs.org/contentdata/maps/daily/FL/1102335/ECDM_20231122_France_floods.pdf)
- [January 2024 Pas-de-Calais flooding](https://watchers.news/2024/01/05/widespread-flooding-hits-pas-de-calais-damaging-more-than-2-000-homes-france/)
- CEMS GFM, [2025 quality assessment report](https://global-flood.emergency.copernicus.eu/news/255-publication-of-the-global-flood-monitoring-annual-product-and-service-quality-assessment-report-2025/), [advisory flags](https://mydewiki.cimafoundation.org/en/myDW/observations/GFM_advisory_flags), [product user manual](https://elib.dlr.de/196316/1/gfm_pum_v20231005_compressed.pdf)
- Bountos et al., [Kuro Siwo](https://arxiv.org/abs/2311.12056)
- Bonafilia et al., [Sen1Floods11](https://openaccess.thecvf.com/content_CVPRW_2020/papers/w11/Bonafilia_Sen1Floods11_A_Georeferenced_Dataset_to_Train_and_Test_Deep_Learning_CVPRW_2020_paper.pdf)
- [Water-IoU protocol for surface-water datasets](https://arxiv.org/pdf/2609.20441)
- [TerraMind](https://arxiv.org/pdf/2504.11171), [Prithvi-EO-2.0](https://arxiv.org/pdf/2412.02732), [PANGAEA](https://arxiv.org/pdf/2412.04204)
- [Domain generalisation for SAR flood segmentation](https://research.sabanciuniv.edu/id/eprint/52161/)
- ERA5 via the [Open-Meteo archive API](https://archive-api.open-meteo.com/)
