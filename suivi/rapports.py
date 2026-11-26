"""Assembler les deux vues HTML à partir des seules sorties calculées sur ROMEO."""
import csv
import json
from datetime import datetime
from collections import Counter
from pathlib import Path
from statistics import median

base=Path(__file__).parent
out=base/"resultats"
data=json.loads((out/"atlas_local/atlas.json").read_text())
data["ia"]=json.loads((out/"temporel/export/couches.json").read_text())
with (out/"inventaire.csv").open() as f:
    utc={row["date"]:datetime.strptime(row["grd"].split("_")[4],"%Y%m%dT%H%M%S").strftime("%H:%M:%S")
         for row in csv.DictReader(f) if row["grd"]}
for date in data["dates"]:
    date["utc"]=utc[date["date"]]
atlas=(base/"atlas.template.html").read_text().replace("__ATLAS__",json.dumps(data,separators=(",",":")))
(out/"atlas.html").write_text(atlas)

jobs=[]
signature=None
derniers={}
for path in sorted((out/"jobs").glob("*/mesures.json"),key=lambda p:int(p.parent.name)):
    essai=json.loads(path.read_text())
    if "repetitions_s" in essai:
        derniers[len(essai["noeuds"])]=path
for path in derniers.values():
    job=json.loads(path.read_text())
    if "repetitions_s" not in job:
        continue
    tiles=list(csv.DictReader((path.parent/"tuiles.csv").open()))
    cle=[(r["date"],r["col"],r["row"],r["pixels"],r["somme_vv"]) for r in tiles]
    if signature is not None and cle!=signature:
        raise ValueError("Différence entre les configurations Slurm")
    signature=cle
    traces=json.loads((path.parent/"taches.json").read_text())
    hosts=Counter(r["noeud"] for r in tiles)
    pics={host:round(max(int(r["rss_pic_kio"]) for r in tiles if r["noeud"]==host)/1024) for host in hosts}
    # Le flux inclut parfois une fin de tâche de la répétition précédente.
    events=[(s["start"],s["stop"],t["worker"],t["thread"])
            for t in traces if t["status"]=="OK" for s in t["startstops"] if s["action"]=="compute"]
    jobs.append(dict(**job,hosts=hosts,pics=pics,events=events))
jobs.sort(key=lambda j:len(j["hosts"]))
if [len(j["hosts"]) for j in jobs]!=[1,2,4]:
    raise ValueError("Il faut les trois configurations complètes")
html=['''<!doctype html><html lang="fr"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Observabilité Dask · Calaisis</title><style>body{background:#102024;color:#e1ece8;font:16px Inter,system-ui,sans-serif;margin:0}main{max-width:1000px;margin:auto;padding:4vw}h1,h2{font-family:Georgia,serif;font-weight:normal}h1{font-size:clamp(40px,6vw,70px);margin:12px 0}a{color:#79d9c8}p{line-height:1.55}td,th{padding:9px;border-bottom:1px solid #485b60;text-align:left}table{border-collapse:collapse}svg{width:100%;background:#172d32}.num{color:#7ae1cd}section{margin-top:32px}.scroll{overflow:auto}</style><main><a href="atlas.html">← Atlas de crue</a><h1>Suivi technique Dask</h1><p>Douze acquisitions Sentinel-1 · 192 fenêtres par répétition · Lecture VV/VH, comptage des pixels valides et somme VV sur scratch partagé. Les sorties des trois configurations sont identiques pour chaque fenêtre.</p><div class="scroll"><table><tr><th>Nœuds</th><th>Durée médiane</th><th>Min – max</th><th>Tuiles/s</th><th>Accélération</th></tr>''']
for j in jobs:
    t=j["repetitions_s"]
    html.append(f'<tr><td>{len(j["hosts"])}</td><td>{median(t):.3f} s</td><td>{min(t):.3f} – {max(t):.3f} s</td><td>{j["tuiles_s"]:.0f}</td><td>{jobs[0]["controle_s"]/median(t):.2f} ×</td></tr>')
html.append('</table></div><p>Un passage de chauffe, puis cinq mesures. Un worker de deux threads par nœud. Les durées excluent la file Slurm, le démarrage du cluster et le téléchargement. Les accès au stockage peuvent bénéficier du cache.</p>')
for j in jobs:
    events=j["events"]
    lanes=sorted(set((e[2],e[3]) for e in events))
    lo=min(e[0] for e in events)
    hi=max(e[1] for e in events)
    html.append(f'<section><h2>{len(j["hosts"])} nœud(s) · Job {j["job"]}</h2><p>Dernière répétition. Chaque segment représente une tâche, chaque ligne un thread de worker. Survoler pour lire sa durée.</p><svg viewBox="0 0 960 {len(lanes)*14+5}" role="img" aria-label="Chronologie des tâches Dask">')
    for a,b,server,thread in events:
        k=lanes.index((server,thread))
        html.append(f'<rect x="{(a-lo)/(hi-lo)*958:.2f}" y="{k*14+1}" width="{max(1,(b-a)/(hi-lo)*958):.2f}" height="10" fill="{["#5cd7bd","#98c0da"][k%2]}"><title>Thread {k+1} · {(b-a)*1000:.1f} ms</title></rect>')
    html.append('</svg><p>'+' · '.join(f'{host} : {n} tuiles, pic RSS du processus {j["pics"][host]} Mio' for host,n in sorted(j["hosts"].items()))+'</p></section>')
(out/"monitoring.html").write_text(''.join(html)+'</main></html>')
