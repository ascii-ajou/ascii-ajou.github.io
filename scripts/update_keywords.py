#!/usr/bin/env python3
"""Build the "What got attention" keyword graphs of conferences.html from paper titles.

One venue per area (VENUES): the one whose submission deadline is nearest.

Input : HOME_PAGE_data/titles.json next to the repo, {"HPDC 2026": ["paper title", ...]} (not committed).
        Titles come from Crossref and the conferences' own paper lists; see SOURCES.
Output: scripts/keywords-section.html, which update_conferences.py places between the calendar
        and the details table.

A paper counts once per keyword if its title matches the keyword's pattern in VOCAB. An edge joins two
keywords that appear together in one title.     python3 -B scripts/update_keywords.py --check   # which areas have a new nearest venue? (exit 1 if any)
    python3 -B scripts/update_keywords.py -v && python3 scripts/update_conferences.py
To swap a venue: add its titles to the input, change its line in VENUES, and write its NOTES (they quote the
counts printed by -v) and SOURCES entries. Remove the old venue's entries.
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
    "HPDC": ("Arch", ("ai", "sys"), 2026),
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
    "Graph processing": r"graph (?:processing|analytics|algorithms?|mining|partition\w*|traversal|pattern)|subgraphs?|(?:large|evolving|dynamic) graphs|communit(?:y|ies)",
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


def L2(en, ko):
    return f'<span class="en">{en}</span><span class="ko">{ko}</span>'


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
NOTES = {
    "HPDC": [
        ("GPUs (10) and quantum computing (8) outnumber LLMs (7).", "GPU(10편)와 양자 컴퓨팅(8편)이 LLM(7편)보다 많음"),
        ("16 of 66 papers are about moving data: I/O, communication, compression.", "66편 중 16편이 I/O·통신·압축, 즉 데이터 이동 문제"),
        ("LLMs appear as a workload to speed up: training (3), inference (3).", "LLM은 학습(3편)과 추론(3편)의 가속 대상으로 등장"),
    ],
    "ATC": [
        ("15 of 26 LLM papers are about inference or serving.", "LLM 26편 중 15편이 추론·서빙"),
        ("LLMs also pair with agents and scheduling (6 each) and KV cache (5).", "LLM은 에이전트·스케줄링(각 6편), KV 캐시(5편)와도 자주 함께 등장"),
        ("Serverless and cloud (21) and networking (20) are nearly as large.", "서버리스·클라우드(21편), 네트워크(20편)도 비슷한 규모"),
    ],
    "ICML": [
        ("LLMs lead with 1,033 papers (16%), over twice the runner-up.", "LLM이 1,033편(16%)으로 2위의 두 배 이상"),
        ("Reasoning, reinforcement learning and agents: over 450 papers each.", "추론 능력, 강화학습, 에이전트가 각각 450편 이상"),
        ("Diffusion (469) is the other large block.", "디퓨전(469편)이 또 하나의 큰 축"),
    ],
    "IROS": [
        ("Manipulation (207) leads, then navigation (126).", "조작(207편)이 1위, 내비게이션(126편)이 2위"),
        ("Manipulation pairs with touch and dexterous hands (31 each) more than with VLAs (14).", "조작은 VLA(14편)보다 촉각·접촉, 정교한 손(각 31편)과 더 자주 등장"),
        ("VLMs, VLAs and LLMs together reach 12%.", "VLM·VLA·LLM은 합쳐서 12%"),
    ],
    "ISLPED": [
        ("After energy (16): accelerators and in-memory computing (13 each).", "에너지(16편) 다음은 가속기와 메모리 내·근접 연산(각 13편)"),
        ("Edge (11) connects to inference (4) and LLMs (3).", "엣지(11편)는 추론(4편), LLM(3편)과 연결"),
        ("Half of the analog papers (3 of 6) are about in-memory computing.", "아날로그 설계 6편 중 3편이 메모리 내 연산"),
    ],
}
# Where each title list came from (English, Korean)
SOURCES = {
    "HPDC": ("Crossref, Dec 2026, over 3 pages only", "Crossref, 2026.12, 4쪽 이상만"),
    "ATC": ("Crossref, Dec 2026", "Crossref, 2026.12"),
    "ICML": ("ICML site, Dec 2026", "ICML 공식 사이트, 2026.12"),
    "IROS": ("Crossref, Dec 2026", "Crossref, 2026.12"),
    "ISLPED": ("Crossref, Dec 2026, no demos", "Crossref, 2026.12, 데모 제외"),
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
    for v, d in data.items():
        area = L2(d["area"], "로보틱스") if d["area"] == "Robotics" else d["area"]
        lines = "".join(f"<li>{L2(html.escape(en), html.escape(ko))}</li>" for en, ko in NOTES[v])
        src = L2(*(html.escape(x) for x in (f"Paper titles: {SOURCES[v][0]}", f"논문 제목: {SOURCES[v][1]}")))
        blocks += (f'<div class="area-block" data-area="{d["area"]}">\n<h3 class="area-name">{area}</h3>\n<div class="area-side">'
                   f'<div class="up-card"></div><h4>{L2(f"{v} {d['year']} keywords", f"{v} {d['year']} 키워드")}</h4>'
                   f'<ul class="kw-notes">{lines}</ul><p class="kw-src">{src}</p></div>\n<div class="kw-graph" data-venue="{v}"></div>\n</div>\n')
    page = ['<section class="alt" id="areas">', '<div class="container">',
            f'<h2 class="section-title">{L2("Upcoming", "다가오는 마감")}</h2>',
            blocks,
            f'<script type="application/json" id="kw-data">{js}</script>',
            '<p class="conf-source">' + L2(
                "Counted from titles only. Circle: papers. Line: topics in the same title.", "제목만으로 집계. 원은 논문 수, 선은 한 제목에 함께 나온 주제.") + '</p>', '</div>', '</section>', '']
    with open(OUT, "w", encoding="utf-8") as f:
        f.write("\n".join(page))
    print(f"keywords: {len(data)} venues, wrote {os.path.relpath(OUT, ROOT)}")


if __name__ == "__main__":
    main()
