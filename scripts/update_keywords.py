#!/usr/bin/env python3
"""Build the "What got attention" keyword graphs of conferences.html from paper titles.

One venue per area (VENUES): the one whose submission deadline is nearest.

Input : HOME_PAGE_data/titles.json next to the repo, {"ATC 2026": ["paper title", ...]} (not committed).
        Titles come from Crossref and the conferences' own paper lists; see SOURCES.
Output: scripts/keywords-section.html, which update_conferences.py places after the calendar;
        main.js shows each graph in its venue's calendar panel.

A paper counts once per keyword if its title matches the keyword's pattern in VOCAB. An edge joins two
keywords that appear together in one title.

    python3 -B scripts/update_keywords.py --check   # which areas have a new nearest venue? (exit 1 if any)
    python3 -B scripts/update_keywords.py -v && python3 scripts/update_conferences.py
To swap a venue: add its titles to the input, and change its lines in VENUES and SOURCES.
"""
import collections
import datetime as dt
import html
import json
import math
import os
import re
import sys

import networkx as nx

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TITLES = os.path.join(os.path.dirname(ROOT), "HOME_PAGE_data", "titles.json")
PAGE = os.path.join(ROOT, "conferences.html")
OUT = os.path.join(ROOT, "scripts", "keywords-section.html")
NODES, EDGES = 14, 20

# Venue -> (area, VOCAB groups that make sense for it, year of its latest edition with a paper list).
# One venue per area: the one whose deadline is nearest.
VENUES = {
    "SC": ("Arch", ("ai", "sys"), 2026),
    "ATC": ("Sys/RT", ("ai", "sys"), 2026),
    "ICML": ("AI/ML", ("ai", "robot"), 2026),
    "IROS": ("Robotics", ("ai", "robot"), 2026),
    "ISLPED": ("EDA", ("ai", "sys", "eda"), 2026),
}
GROUPS = {"ai": 0, "sys": 1, "eda": 2, "robot": 2}  # colour slot: AI method / system & hardware / design or robot task

# Display name -> regex over a normalized title (lower case, punctuation turned into spaces). Built from the
# most frequent 1-3 word phrases of the titles; spelling variants of one topic are merged.
VOCAB = {
  "ai": {
    "LLM": r"llms?|large language models?|language model(?:s|ing)?(?<!vision language model)(?<!vision language models)",
    "VLM / multimodal": r"vlms?|mllms?|lvlms?|vision language(?! action)|multimodal|multi modal|omni modal",
    "VLA": r"vlas?|vision language action",
    "World model": r"world (?:action )?model(?:s|ing)?",
    "Diffusion": r"diffusion|flow matching",
    "Reinforcement learning": r"reinforcement|rl|grpo|ppo|policy optimization",
    "Agent": r"agents?|agentic|multi agent",
    "Reasoning": r"reasoning|chain of thought|cot",
    "Mixture of experts": r"moes?|mixtures? of experts?",
    "Fine-tuning": r"fine tun(?:ing|ed|e)|finetun(?:ing|ed|e)|lora|low rank adaptation|post training",
    "Transformer / attention": r"transformers?|attention",
    "Video": r"videos?",
    "3D / Gaussian splatting": r"gaussian splatting|3dgs|gaussians|nerfs?|neural rendering|3d reconstruction|radiance fields?",
    "Graph learning": r"gnns?|graph neural|graph learning|graph transformers?|graph representation",
    "Federated learning": r"federated",
    "Representation learning": r"representation learning|self supervised|contrastive",
    "Continual learning": r"continual|lifelong|incremental learning",
    "Time series": r"time series|forecasting",
    "Safety / robustness": r"safety|safe|jailbreak\w*|adversarial|robustness|backdoors?|unlearning",
    "Interpretability": r"interpretab\w+|explainab\w+|sparse autoencoders?|mechanistic",
    "Benchmark": r"benchmark(?:s|ing)?|\w+bench",
    "Alignment": r"alignment|preference optimization|dpo|reward models?|rlhf",
    "Test-time adaptation": r"test time|inference time",
    "Detection / segmentation": r"object detection|segmentation",
    "Neural network": r"neural networks?|dnns?|cnns?",
    "Spiking / neuromorphic": r"spiking|snns?|neuromorphic",
  },
  "sys": {
    "Inference / serving": r"inference|serving",
    "Model training": r"(?:llm|model|distributed|scale|dnn|efficient|fast|pre) (?:pre ?)?training|training systems?",
    "KV cache": r"kv(?: ?caches?| caching)?|key value caches?|prefix (?:cach\w+|reuse)",
    "Speculative decoding": r"speculative (?:decoding|inference)|speculative",
    "Quantization / low-bit": r"quantiz\w+|low bit\w*|bitwidth|low precision|mixed precision|floating point|\d bit",
    "Sparsity": r"spars\w+|pruning",
    "GPU": r"gpus?",
    "Accelerator": r"accelerators?|npus?|tpus?|systolic",
    "FPGA": r"fpgas?",
    "RISC-V": r"risc v",
    "Near-/in-memory computing": r"pim|cim|imc|ndp|nmp|pnm|(?:processing|computing|compute|computation|search) (?:in|near|using) (?:\w+ )?memory|in memory|near memory|near data|near bank|(?:in|near) (?:dram|sram|storage|cache)",
    "DRAM / HBM": r"drams?|hbm\d?|rowhammer|row hammer|lpddr\w*|ddr\d",
    "CXL / remote memory": r"cxl|(?:disaggregated|remote|remote virtual|tiered|far|pooled) memory|memory (?:pool\w*|tiering|disaggregation)",
    "PD disaggregation": r"pd disaggregat\w+|prefill decode|disaggregated (?:llm|multi lora)",
    "Cache / prefetching": r"(?<!kv )(?<!value )(?<!context )caches?|prefetch\w*",
    "Storage / I/O": r"storage|ssds?|flash|file ?systems?|key value stores?|nvme\w*|nand|rocksdb|lustre|i os?",
    "Network / communication": r"interconnects?|nocs?|rdma|roce|tcp|congestion|collectives?|communications?|datacenter|(?<!neural )(?<!isomorphism )networks?",
    "Data compression": r"compress\w+",
    "Bug finding / testing": r"fuzz\w*|sanitiz\w+|bugs?|race (?:detection|conditions?)|debug\w*|misuses?|violations?|memory error detection",
    "Chiplet / 3D integration": r"chiplets?|wafer scale|3d ics?|hybrid bonding|2 5d|3d dram|3d stacked|3d integrat\w+|interposers?",
    "Scheduling": r"schedul\w+",
    "Compiler": r"compil\w+",
    "Quantum computing": r"(?<!post )quantum(?! resilient)|qubits?|qec",
    "Homomorphic encryption": r"homomorphic|fhe|ckks|tfhe",
    "Security": r"secur\w+|attacks?|side channels?|confidential|trusted execution|tees?|enclaves?|vulnerabilit\w+",
    "Fault tolerance": r"fault\w*|failures?|soft errors?|resilien\w+|reliability|error correction|silent data corruption|checkpoint\w*",
    "Real-time": r"real time|deadlines?|worst case execution|wcet|time sensitive|timing analysis|schedulability",
    "Serverless / cloud": r"serverless|(?<!point )cloud|containers?|virtual machines?|vms?|virtualization|microvms?|multi tenant",
    "OS kernel": r"kernels?(?= extension| bypass| memory)|linux|ebpf|operating systems?|unikernels?",
    "Verification": r"verif\w+|formal|proofs?",
    "Edge / mobile": r"edge(?= ai| device| llm| comput| platform| inference| deploy| system| accelerat| intelligence| soc)|on device|mobile(?! manipul| robot| nav)|smartphones?|wearables?|the edge|tinyml",
    "Vector search / RAG": r"vector (?:search|databases?|index\w*|retrieval)|nearest neighbou?rs?|rag|retrieval augmented",
    "Graph processing": r"triangle counting|cliques?|graph (?:processing|analytics|algorithms?|mining|partition\w*|traversal|pattern)|subgraphs?|(?:large|evolving|dynamic) graphs|communit(?:y|ies)",
    "Performance characterization": r"characteriz\w+|profil\w+|performance (?:analysis|model\w*|evaluation)",
    "Simulation": r"simulat\w+",
    "Energy / power": r"energy|power|carbon|thermal",
  },
  "eda": {
    "Placement & routing": r"placement|placers?|routing|routers?|floorplan\w*|physical design|legalization",
    "RTL / HDL generation": r"rtl|verilog|hdls?|hardware description",
    "Logic synthesis": r"logic synthesis|logic optimization|technology mapping|high level synthesis|hls",
    "Analog design": r"analog|mixed signal|amplifiers?|spice",
    "Timing closure": r"timing|clock tree|clock",
    "Design space exploration": r"design space|dse",
    "HW/SW co-design": r"co design\w*|codesign\w*|co optimi[sz]\w+",
    "Hyperdimensional computing": r"hyperdimensional|hdc",
    "Lithography / yield": r"lithograph\w+|opc|masks? optimization|yield",
  },
  "robot": {
    "Manipulation": r"manipulat\w+(?<!loco manipulation)|grasp\w*|pick and place",
    "Dexterous hand": r"dext[e]?rous|dexterity|in hand|multi finger\w*",
    "Humanoid": r"humanoids?|whole body|loco manipulation",
    "Legged locomotion": r"locomotion|legged|quadruped\w*|bipedal",
    "Navigation": r"navigat\w+",
    "Motion planning": r"motion planning|path planning|trajectory (?:planning|optimization)|planners?|task and motion",
    "Imitation learning": r"imitation|demonstrations?|behaviou?r cloning|teleoperat\w+|visuomotor",
    "Tactile / contact-rich": r"tactile|contact|touch|visuotactile|haptic\w*",
    "Sim-to-real": r"sim to real|sim2real|real to sim|real2sim|sim and real",
    "SLAM / localization": r"slam|locali[sz]ation|odometry|place recognition",
    "Autonomous driving": r"autonomous driving|self driving|autonomous vehicles?|driving",
    "Aerial / UAV": r"uavs?|drones?|quadrotors?|aerial|multirotors?",
    "Human-robot interaction": r"human robot|hri|human ai|egocentric|human videos?",
    "Soft / continuum robot": r"soft (?:robot\w*|grippers?|actuators?|hands?|fingers?|manipulators?|bod\w+)|continuum|deformable",
    "Multi-robot": r"multi robots?|swarms?|multi arm|robot teams?",
    "Surgical / medical": r"surg\w+|endoscop\w+|medical|clinical",
    "LiDAR / point cloud": r"lidars?|point clouds?",
    "Embodied / cross-embodiment": r"embodied|embodiments?",
    "Model predictive control": r"mpc|predictive control|mppi",
  },
}


def norm(t):
    return " ".join(re.findall(r"[a-z0-9]+", t.lower()))


def place(names, edges, w, h, radius, char, line, seed):
    """Force layout in a w x h box, then push apart nodes whose circle+label boxes overlap."""
    g = nx.Graph()
    # a faint pull between all pairs keeps loosely linked topics from drifting to the corners
    g.add_edges_from(((a, b) for i, a in enumerate(names) for b in names[i + 1:]), weight=0.06)
    for a, b, _, s in edges:
        g.add_edge(a, b, weight=0.3 + 2 * s)
    p = nx.spring_layout(g, k=1.6 / math.sqrt(len(names)), iterations=150, seed=seed)
    xs, ys = [v[0] for v in p.values()], [v[1] for v in p.values()]
    pos = {n: [(v[0] - min(xs)) / (max(xs) - min(xs)) * w, (v[1] - min(ys)) / (max(ys) - min(ys)) * h] for n, v in p.items()}
    half = {n: max(radius[n], len(n) * char / 2) + 4 for n in names}
    for _ in range(400):
        moved = False
        for i, a in enumerate(names):
            for b in names[i + 1:]:
                dx, dy = pos[b][0] - pos[a][0], (pos[b][1]) - (pos[a][1])
                ox, oy = half[a] + half[b] - abs(dx), radius[a] + radius[b] + line + 8 - abs(dy)
                if ox > 0.5 and oy > 0.5:
                    moved = True
                    k = 0 if ox < oy else 1
                    d = min(ox, oy) / 2 + 0.2
                    s = 1 if (dx, dy)[k] >= 0 else -1
                    pos[a][k] -= s * d
                    pos[b][k] += s * d
        for n in names:
            pos[n][0] = min(max(pos[n][0], half[n]), w - half[n])
            pos[n][1] = min(max(pos[n][1], radius[n] + 4), h - radius[n] - line - 4)
        if not moved:
            return pos
    return None


def layout(names, edges, w, h, radius, char, line):
    """Best of many seeds: no overlapping labels, short edges, few crossings, few edges through circles."""
    best = None
    for seed in range(60):
        pos = place(names, edges, w, h, radius, char, line, seed)
        if not pos:
            continue
        seg = [(pos[a], pos[b], a, b) for a, b, _, _ in edges]
        side = lambda p, q, r: (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0]) > 0
        cross = sum(side(p, q, r) != side(p, q, t) and side(r, t, p) != side(r, t, q)
                    for i, (p, q, a, b) in enumerate(seg) for r, t, c, d in seg[i + 1:] if not {a, b} & {c, d})
        through = 0
        for p, q, a, b in seg:
            l2 = (q[0] - p[0]) ** 2 + (q[1] - p[1]) ** 2
            for n in names:
                if n not in (a, b):
                    u = max(0, min(1, ((pos[n][0] - p[0]) * (q[0] - p[0]) + (pos[n][1] - p[1]) * (q[1] - p[1])) / l2))
                    through += math.hypot(p[0] + u * (q[0] - p[0]) - pos[n][0], p[1] + u * (q[1] - p[1]) - pos[n][1]) < radius[n] + 3
        score = sum(math.dist(p, q) for p, q, _, _ in seg) / math.hypot(w, h) + 0.25 * cross + 0.5 * through
        if best is None or score < best[0]:
            best = (score, pos)
    if best is None:
        sys.exit(f"no layout without overlapping labels at {w}x{h}")
    return {n: [round(x), round(y)] for n, (x, y) in best[1].items()}


def analyse(titles):
    out = {}
    for venue, (area, groups, year) in VENUES.items():
        ts = titles[f"{venue} {year}"]
        min_n, min_pair = (3, 1) if len(ts) < 500 else (10, 5)
        rx = {k: (re.compile(rf"\b(?:{p})\b"), g) for g in groups for k, p in VOCAB[g].items()}
        hits = [{k for k, (r, _) in rx.items() if r.search(norm(t))} for t in ts]
        cnt = collections.Counter(k for h in hits for k in h)
        top = [k for k, _ in sorted(cnt.items(), key=lambda x: (-x[1], x[0]))[:NODES] if cnt[k] >= min_n]
        pair = collections.Counter((a, b) for h in hits for a in h for b in h if a < b and a in top and b in top)
        # strength = cosine similarity; every keyword keeps its best links, then the strongest fill up
        s = sorted(((a, b, n, n / math.sqrt(cnt[a] * cnt[b])) for (a, b), n in pair.items() if n >= min_pair),
                   key=lambda x: (-x[3], x[0], x[1]))
        keep = []
        for k in top:
            keep += [e for e in s if k in e[:2]][:2]
        keep = sorted(set(keep), key=lambda x: -x[3])
        keep += [e for e in s if e not in keep][:max(0, EDGES - len(keep))]
        rmax = math.sqrt(cnt[top[0]])
        radius = {k: 6 + 24 * math.sqrt(cnt[k]) / rmax for k in top}
        wide = layout(top, keep, 720, 580, radius, 7.8, 18)
        tall = layout(top, keep, 480, 960, radius, 11, 24)
        idx = {k: i for i, k in enumerate(top)}
        out[venue] = {
            "area": area, "year": year, "total": len(hits),
            "nodes": [{"k": k, "n": cnt[k], "g": GROUPS[rx[k][1]], "r": round(radius[k], 1), "w": wide[k], "t": tall[k]} for k in top],
            "edges": [[idx[a], idx[b], n] for a, b, n, _ in keep],
        }
        out[venue]["_all"], out[venue]["_pair"] = cnt, pair
    return out


# Three lines per venue: what the counts show. Check against `-v` output before editing.
# Where the titles came from, for the record (not shown on the page)
SOURCES = {
    "SC": "sc26.conference-program.com contributors page (type Paper), Dec 2026",
    "ATC": "Crossref, Dec 2026",
    "ICML": "ICML site, Dec 2026",
    "IROS": "Crossref, Dec 2026",
    "ISLPED": "Crossref, Dec 2026, no demos",
}


def nearest():
    """Nearest venue per area among announced deadlines, the same rule as the cards in main.js."""
    data = json.loads(re.search(r'id="conf-data">(.*?)</script>', open(PAGE, encoding="utf-8").read(), re.S)[1])
    now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    best = {}
    for c in data:
        ahead = [d["utc"] for d in c["deadlines"] if d["utc"] >= now]
        if ahead and (c["area"] not in best or min(ahead) < best[c["area"]][1]):
            best[c["area"]] = (c["name"], min(ahead))
    return best


def check():
    changed = 0
    current = {v[0]: k for k, v in VENUES.items()}
    best = nearest()
    for area, old in current.items():
        name, when = best.get(area, (old, "no announced deadline, keep the graph"))
        changed += name != old
        print(f"{'CHANGED' if name != old else 'same   '} {area}: graph {old}, nearest {name} ({when})")
    sys.exit(1 if changed else 0)


def main():
    if "--check" in sys.argv:
        check()
    titles = json.load(open(TITLES, encoding="utf-8"))
    data = analyse(titles)
    if "-v" in sys.argv:
        for a, d in data.items():
            print("\n##", a, d["total"])
            print(", ".join(f"{k} {n} ({100 * n / d['total']:.1f}%)" for k, n in d["_all"].most_common(26)))
            print("; ".join(f"{x}+{y} {n}" for (x, y), n in d["_pair"].most_common(12)))
    for d in data.values():
        del d["_all"], d["_pair"]
    js = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    blocks = ""
    for v in data:
        blocks += f'<div class="kw-block" data-venue="{v}"><div class="kw-graph" data-venue="{v}"></div></div>\n'
    # Hidden store: main.js moves each block into its venue's panel in the calendar
    page = ['<div id="kw-store" hidden>', blocks + '</div>', f'<script type="application/json" id="kw-data">{js}</script>', '']
    with open(OUT, "w", encoding="utf-8") as f:
        f.write("\n".join(page))
    print(f"keywords: {len(data)} venues, wrote {os.path.relpath(OUT, ROOT)}")


if __name__ == "__main__":
    main()
