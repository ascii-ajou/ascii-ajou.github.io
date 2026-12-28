#!/usr/bin/env python3
"""Build the "What got attention" keyword graphs of conferences.html from paper titles.

One venue per area (VENUES): the one whose submission deadline is nearest.

Input : HOME_PAGE_data/titles-<YEAR>.json next to the repo, {"venue": ["paper title", ...]}
        (not committed). Titles come from Crossref and the conferences' own paper lists; see SOURCE_EN.
Output: scripts/keywords-section.html, which update_conferences.py places between the calendar
        and the details table.

A paper counts once per keyword if its title matches the keyword's pattern in VOCAB. An edge joins two
keywords that appear together in one title. Run by hand when the nearest venue of an area changes:
    python3 scripts/update_keywords.py && python3 scripts/update_conferences.py
First add the venue's titles to the input, swap it in VENUES and rewrite its NOTES (they quote the counts).
"""
import collections
import html
import json
import math
import os
import re
import sys

import networkx as nx

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
YEAR = 2026
TITLES = os.path.join(os.path.dirname(ROOT), "HOME_PAGE_data", f"titles-{YEAR}.json")
OUT = os.path.join(ROOT, "scripts", "keywords-section.html")
NODES, EDGES = 18, 30

# Venue -> (area, VOCAB groups that make sense for it). One venue per area: the one whose deadline is nearest.
VENUES = {
    "HPDC": ("Arch", ("ai", "sys")),
    "ATC": ("Sys/RT", ("ai", "sys")),
    "ICML": ("AI/ML", ("ai", "robot")),
    "IROS": ("Robotics", ("ai", "robot")),
    "ISLPED": ("EDA", ("ai", "sys", "eda")),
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
    for venue, (area, groups) in VENUES.items():
        ts = titles[venue]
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
        wide = layout(top, keep, 1000, 560, radius, 8.2, 18)
        tall = layout(top, keep, 480, 960, radius, 11, 24)
        idx = {k: i for i, k in enumerate(top)}
        out[venue] = {
            "area": area, "total": len(hits),
            "nodes": [{"k": k, "n": cnt[k], "g": GROUPS[rx[k][1]], "r": round(radius[k], 1), "w": wide[k], "t": tall[k]} for k in top],
            "edges": [[idx[a], idx[b], n] for a, b, n, _ in keep],
        }
        out[venue]["_all"], out[venue]["_pair"] = cnt, pair
    return out


# Three lines per venue: what the counts show. Check against `-v` output before editing.
NOTES = {
    "HPDC": [
        ("GPUs (10 papers) lead, and quantum computing (8) comes next, ahead of LLMs (7).",
         "GPU(10편)가 가장 많고, 양자 컴퓨팅(8편)이 LLM(7편)보다 앞서 두 번째입니다."),
        ("Storage and I/O, communication and data compression together cover 16 of 66 papers, so moving data looks like a central problem.",
         "스토리지·I/O, 통신, 데이터 압축을 합치면 66편 중 16편으로, 데이터 이동이 핵심 문제로 보입니다."),
        ("LLM papers split evenly between training (3) and inference (3): here LLMs are a workload to speed up.",
         "LLM 논문은 학습(3편)과 추론(3편)에 고르게 나뉘어, LLM을 가속할 워크로드로 다룹니다."),
    ],
    "ATC": [
        ("LLMs are the top topic (26 of 135), and 15 of those papers are about inference or serving.",
         "LLM이 135편 중 26편으로 가장 많고, 그중 15편이 추론·서빙을 다룹니다."),
        ("Around serving, KV cache (8), scheduling (10) and prefill/decode disaggregation (4) stand out: the focus is on managing memory and requests.",
         "서빙 주변으로 스케줄링(10편), KV 캐시(8편), PD 분리(4편)가 이어져, 메모리와 요청 관리가 초점으로 보입니다."),
        ("Classic systems topics are just as visible: serverless and cloud (21), networking (20), and bug finding (12), where no title mentions LLMs.",
         "서버리스·클라우드(21편), 네트워크(20편), 버그 탐지(12편) 같은 전통 시스템 주제도 비중이 큽니다."),
    ],
    "ICML": [
        ("LLMs appear in 1,033 of 6,615 titles (16%), more than twice as often as any other topic.",
         "LLM이 6,615편 중 1,033편(16%)의 제목에 나와, 다른 어떤 주제보다 두 배 이상 많습니다."),
        ("Reasoning (482), reinforcement learning (466) and agents (458) are nearly equal and all link to LLMs, so much of the LLM work seems to be about making models think and act.",
         "추론 능력(482편), 강화학습(466편), 에이전트(458편)가 비슷한 규모로 모두 LLM과 이어져, LLM 연구의 상당 부분이 모델을 생각하고 행동하게 하는 데 있는 것으로 보입니다."),
        ("Diffusion (469) is the other large block, and safety, alignment or interpretability appear in 613 papers (9%).",
         "디퓨전(469편)이 또 하나의 큰 축이고, 안전성·정렬·해석 가능성은 합쳐서 613편(9%)입니다."),
    ],
    "IROS": [
        ("Manipulation leads with 207 of 1,487 papers (14%), ahead of navigation (126).",
         "조작(manipulation)이 1,487편 중 207편(14%)으로 가장 많고, 내비게이션(126편)이 뒤를 잇습니다."),
        ("Its strongest links are to tactile or contact-rich sensing and to dexterous hands (31 each), more than to VLAs (14): contact and hands draw at least as much attention as large models.",
         "조작은 촉각·접촉(31편), 정교한 손(31편)과 가장 많이 함께 나오고 VLA(14편)보다 많아, 큰 모델 못지않게 손과 접촉이 주목받은 것으로 보입니다."),
        ("VLMs, VLAs or LLMs appear in 179 papers (12%), so foundation models take a visible share of robotics work.",
         "VLM·VLA·LLM은 합쳐서 179편(12%)으로, 파운데이션 모델이 로봇 연구에서도 적지 않은 비중을 차지합니다."),
    ],
    "ISLPED": [
        ("Beyond energy itself (16 of 60), accelerators and near- or in-memory computing (13 each) lead; 24 papers touch at least one of the two.",
         "주제 자체인 에너지(60편 중 16편)를 빼면 가속기와 메모리 내·근접 연산(각 13편)이 앞서고, 둘 중 하나라도 다룬 논문이 24편입니다."),
        ("Edge and mobile (11) links to inference (4) and LLMs (3): running LLMs on small devices is treated as a low-power problem.",
         "엣지·모바일(11편)이 추론(4편), LLM(3편)과 이어져, 작은 기기에서 LLM을 돌리는 일이 저전력 연구의 한 과제로 다뤄집니다."),
        ("Hyperdimensional computing and Gaussian splatting (3 each) show interest in workloads beyond standard neural networks.",
         "초차원 컴퓨팅과 가우시안 스플래팅(각 3편)은 일반 신경망 밖의 워크로드에도 관심이 있음을 보여 줍니다."),
    ],
}
SOURCE_EN = ("Topics are counted from paper titles only, once per topic per paper. Different spellings of a topic are merged, and one paper can count toward several topics. "
             "Paper lists: Crossref (HPDC, ATC, IROS, ISLPED) and the ICML 2026 site, collected December 2026. "
             "HPDC leaves out items of 3 pages or fewer, ISLPED leaves out demo abstracts.")
SOURCE_KO = ("논문 제목만으로 집계했으며, 한 논문은 주제마다 한 번만 셉니다. 같은 주제의 다른 표기는 합쳤고, 한 논문이 여러 주제에 들어갈 수 있습니다. "
             "논문 목록: Crossref (HPDC, ATC, IROS, ISLPED), ICML 2026 공식 사이트, 2026년 12월 수집. "
             "HPDC는 3쪽 이하 원고를, ISLPED는 데모 초록을 제외했습니다.")


def main():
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
    btn, notes = "", ""
    for i, (v, d) in enumerate(data.items()):
        area = L2(d["area"], "로보틱스") if d["area"] == "Robotics" else d["area"]
        btn += (f'<button{" class=on" if i == 0 else ""} aria-pressed="{"true" if i == 0 else "false"}" data-venue="{v}">'
                f'<span class="kw-area">{area}</span> {v}</button>')
        lines = "".join(f"<li>{L2(html.escape(en), html.escape(ko))}</li>" for en, ko in NOTES[v])
        notes += f'<ul class="kw-notes" data-venue="{v}"{"" if i == 0 else " hidden"}>{lines}</ul>'
    page = ['<section id="keywords">', '<div class="container">',
            f'<h2 class="section-title">{L2(f"Keywords of {YEAR}", f"{YEAR}년 주목받은 키워드")}</h2>',
            '<p class="conf-intro">' + L2(
                f"What the {YEAR} papers were about, at the venue with the nearest deadline in each area. A larger circle means more papers; a line joins topics that share a title.",
                f"분야마다 마감이 가장 가까운 학회의 {YEAR}년 논문이 어떤 주제를 다뤘는지 보여줍니다. 원이 클수록 논문이 많고, 선은 한 제목에 함께 나온 주제를 잇습니다.") + '</p>',
            f'<div class="conf-filter kw-filter" role="group" aria-label="Venue">{btn}</div>',
            notes, '<div class="kw-graph"></div>',
            f'<script type="application/json" id="kw-data">{js}</script>',
            '<p class="conf-source">' + L2(SOURCE_EN, SOURCE_KO) + '</p>', '</div>', '</section>', '']
    with open(OUT, "w", encoding="utf-8") as f:
        f.write("\n".join(page))
    print(f"keywords: {len(data)} venues, wrote {os.path.relpath(OUT, ROOT)}")


if __name__ == "__main__":
    main()
