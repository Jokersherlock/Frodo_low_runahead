"""Render internal v3 lifetime references and audit their source checkpoints."""

from datetime import datetime
import hashlib
import json
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[3]
SOURCE = ROOT / "src/py/uinstv3"
sys.path.insert(0, str(SOURCE))
from memory_layout import REGIONS, PORTS, validate
from kem_programs import DESCRIPTORS, build_program


OUT = Path(__file__).parent / "memory_lifetimes"
FONT = Path("C:/Windows/Fonts/msyh.ttc")
BOLD = Path("C:/Windows/Fonts/msyhbd.ttc")
NS = "http://www.w3.org/2000/svg"
ET.register_namespace("", NS)

PALETTE = {
    "-": ("#ffffff", "#77828c"),
    "H": ("#edf0f3", "#36434d"),
    "R": ("#e4effa", "#243f57"),
    "W": ("#e4f2e9", "#244b35"),
    "RW": ("#fff0d7", "#65451d"),
    "D": ("#f6f6f6", "#77828c"),
}


def row(label, *cells):
    return label, [tuple(c.split("|", 1)) if "|" in c else (c, "") for c in cells]


PANELS = [
    dict(
        name="keygen", title="KeyGen：E 原位变为 B，S 保留",
        phases=["K0\n输入", "K1\n生成 seedA", "K2\n采样 S / E", "K3\nAS + E", "K4\n复制 seedA", "K5\n计算 pkh"],
        rows=[
            row("RAM0 · B 区\n0..2687", "-", "-", "W|E", "RW|E → B", "H|B", "R|B / 输出"),
            row("RAM0 · S 区\n2688..4031", "-", "-", "W|S", "R|S", "H|S", "H|S / 输出"),
            row("RAM1 · 临时 seedA\n2752..2753", "-", "W|seedA", "H|seedA", "R|seedA", "R|读后释放", "D|旧值残留"),
            row("RAM0 · 固定 seedA\n4080..4081", "-", "-", "-", "-", "W|16 B 复制", "R|seedA / 输出"),
            row("RAM1 · pkh\n2732..2735", "-", "-", "-", "-", "-", "W|pkh / 输出"),
        ],
        note="K4 只搬移 16 B seedA；B/S/E 无大矩阵搬移。K3 复用 128-bit 行累加状态。",
    ),
    dict(
        name="encap", title="Encap：先算 V / C，再覆盖 E' 生成 B'",
        phases=["E0\n输入", "E1\npkh / 派生", "E2\n连续采样", "E3\nS'B + E''", "E4\n编码 / 加法", "E5\nS'A + E'", "E6\n密文哈希"],
        rows=[
            row("RAM0 · B 区\n0..2687", "W|输入 B", "R|H(pk)", "H|B", "R|B 最后读取", "D|原位保留", "D|原位保留", "D|原位保留"),
            row("RAM0 · S 区\n2688..4031", "-", "-", "W|S'", "R|S'", "H|S'", "R|S' 最后读取", "D|旧值残留"),
            row("RAM1 · 大矩阵区\n0..2687", "-", "-", "W|E'", "H|E'", "H|E'", "RW|E' → B'", "R|B' / 输出"),
            row("RAM1 · V 区\n2704..2719", "-", "-", "W|E''", "RW|E'' → V", "RW|V → C", "H|C", "R|C / 输出"),
            row("RAM0 · 编码缓冲\n4064..4079", "-", "-", "-", "-", "RW|Encode(mu)", "D|旧值残留", "D|旧值残留"),
            row("RAM1 · ss_received\n2744..2747", "-", "-", "-", "-", "-", "-", "W|最终 ss"),
        ],
        note="E2 的 S'/E'/E'' 连续采样但分区落盘；E3、E4、E5 按宏指令顺序执行。",
    ),
    dict(
        name="decap", title="Decap：先保存短哈希候选，再释放原 B' / S",
        phases=["D0\n输入", "D1\n解码 mu", "D2\n原密文哈希", "D3\n再采样", "D4\nV / C'", "D5\n重算 B''", "D6\n重算哈希", "D7\nCHECK", "D8\nSELECT"],
        rows=[
            row("RAM0 · B 区\n0..2687", "W|输入 B", "H|B", "H|B", "H|B", "R|最后读取", "D|原位保留", "D|原位保留", "D|原位保留", "D|原位保留"),
            row("RAM0 · S 区\n2688..4031", "W|输入 S", "R|原 S 最后用", "D|原 S 可释放", "W|S → S'", "R|S'", "R|S' 最后用", "D|旧值残留", "D|旧值残留", "D|旧值残留"),
            row("RAM1 · 大矩阵区\n0..2687", "W|收到 B'", "R|B'S", "R|两次原 ct 哈希", "W|原 B' → E'", "H|E'", "RW|E' → B''", "R|重算 B''", "D|旧值残留", "D|旧值残留"),
            row("RAM1 · 原 C\n2688..2703", "W|收到 C", "R|复制至 M", "R|原 ct 哈希", "D|原值保留", "D|原值保留", "D|原值保留", "D|原值保留", "D|原值保留", "D|原值保留"),
            row("RAM1 · V 区\n2704..2719", "-", "-", "-", "W|E''", "RW|E'' → V → C'", "H|C'", "R|重算 C'", "D|旧值残留", "D|旧值残留"),
            row("RAM0 · M / 最终输出\n4048..4063", "-", "RW|C 副本 → M", "D|已 Decode", "D|可复用", "D|可复用", "D|可复用", "D|可复用", "D|可复用", "W|最终 ss"),
            row("RAM1 · 接受候选\n2744..2747", "-", "-", "W|H(原 ct || k')", "H|候选", "H|候选", "H|候选", "H|候选", "R|比较", "R|选择输入"),
            row("RAM1 · 拒绝候选\n2748..2751", "-", "-", "W|H(原 ct || fb)", "H|候选", "H|候选", "H|候选", "H|候选", "H|候选", "R|选择输入"),
            row("RAM1 · 重算候选\n2752..2755", "-", "-", "-", "-", "-", "-", "W|H(重算 ct || k')", "R|比较", "D|旧值残留"),
        ],
        note="D2 两次哈希结束后才覆盖原 B'。当前为 ss/ss' 比较变体；D8 将 ss 写入已释放的 M 区前 16/24/32 B。",
    ),
]


class Scene:
    """Use the same coordinates for PNG and an editable vector companion."""

    def __init__(self, width, height):
        self.image = Image.new("RGB", (width, height), "white")
        self.draw = ImageDraw.Draw(self.image)
        self.svg = ET.Element(f"{{{NS}}}svg", width=str(width), height=str(height), viewBox=f"0 0 {width} {height}")
        self.rect(0, 0, width, height, "#ffffff")
        self.fonts = {}

    def rect(self, x, y, w, h, fill):
        self.draw.rectangle((x, y, x + w, y + h), fill=fill)
        ET.SubElement(self.svg, f"{{{NS}}}rect", x=str(x), y=str(y), width=str(w), height=str(h), fill=fill)

    def font(self, size, bold):
        key = size, bold
        if key not in self.fonts:
            self.fonts[key] = ImageFont.truetype(str(BOLD if bold else FONT), size)
        return self.fonts[key]

    def text(self, x, y, value, size=23, fill="#17232b", bold=False, center=False, max_width=None):
        font = self.font(size, bold)
        lines = value.split("\n")
        line_height = size + 10
        for i, line in enumerate(lines):
            width = self.draw.textlength(line, font=font)
            if max_width is not None and width > max_width:
                raise ValueError(f"Text exceeds reserved width: {line!r}: {width} > {max_width}")
            left = x - width / 2 if center else x
            top = y + i * line_height
            self.draw.text((left, top), line, font=font, fill=fill, anchor="lt")
            node = ET.SubElement(self.svg, f"{{{NS}}}text", x=str(x if center else left), y=str(top),
                                 fill=fill, attrib={"font-family": "Microsoft YaHei, sans-serif", "font-size": str(size),
                                                   "font-weight": "700" if bold else "400", "dominant-baseline": "text-before-edge",
                                                   "text-anchor": "middle" if center else "start"})
            node.text = line

    def save(self, name):
        self.image.save(OUT / f"{name}.png")
        ET.ElementTree(self.svg).write(OUT / f"{name}.svg", encoding="utf-8", xml_declaration=True)


def render(panel):
    width, left, right, label_width = 2520, 44, 44, 340
    columns = len(panel["phases"])
    cell_width = (width - left - right - label_width) / columns
    row_height, header_top, header_height = 82, 174, 84
    height = header_top + header_height + len(panel["rows"]) * row_height + 94
    scene = Scene(width, height)
    scene.text(left, 24, panel["title"], size=36, bold=True)
    scene.text(left, 82, "内部参考 · 当前四路 v3 · 最大固定地址布局 · 横轴为阶段，不代表周期比例", size=23, fill="#53616b")
    legend_x = left
    for key, label in [("W", "W 写入"), ("R", "R 读取"), ("RW", "RW 原位更新"), ("H", "H 必须保留"), ("D", "D 后续不再读")]:
        scene.rect(legend_x, 125, 24, 24, PALETTE[key][0])
        scene.text(legend_x + 34, 124, label, size=21)
        legend_x += 300
    scene.text(left, header_top + 20, "区域 / 64-bit 字地址", size=23, bold=True, max_width=label_width - 16)
    for c, label in enumerate(panel["phases"]):
        x = left + label_width + c * cell_width
        scene.rect(x + 2, header_top, cell_width - 4, header_height - 6, "#edf0f3")
        scene.text(x + cell_width / 2, header_top + 10, label, size=23, center=True, bold=True, max_width=cell_width - 18)
    for r, (label, cells) in enumerate(panel["rows"]):
        assert len(cells) == columns
        y = header_top + header_height + r * row_height
        scene.rect(left, y, label_width - 6, row_height - 6, "#f6f7f8")
        scene.text(left + 12, y + 11, label, size=22, max_width=label_width - 30)
        for c, (state, value) in enumerate(cells):
            x = left + label_width + c * cell_width
            bg, fg = PALETTE[state]
            scene.rect(x + 2, y, cell_width - 4, row_height - 6, bg)
            if state != "-":
                scene.text(x + 12, y + 8, state, size=18, fill=fg, bold=True)
                scene.text(x + cell_width / 2, y + 38, value, size=21, fill=fg, center=True, max_width=cell_width - 16)
            else:
                scene.text(x + cell_width / 2, y + 28, "—", size=21, fill=fg, center=True)
    scene.text(left, height - 69, panel["note"], size=23, max_width=width - left - right)
    scene.text(left, height - 33, "H/D 描述算法后续用途；D 不表示清零。小区域详见 memory_lifetimes.md。", size=20, fill="#53616b")
    scene.save(panel["name"])
    return scene.image


def audit_sources():
    summary = validate()
    programs = []
    watched = {"MOV", "MATMUL", "AMATMUL", "ENCDEC", "MATADD", "CHECK", "SELECT"}
    for n in (640, 976, 1344):
        for algorithm in ("keygen", "encap", "decap"):
            words, listing = build_program(n, algorithm)
            moves = [i for i in listing if i["name"] == "MOV"]
            expected = {"keygen": [(0, 13, 2)], "encap": [], "decap": [(12, 6, 16)]}[algorithm]
            assert [(i["fields"]["src0"], i["fields"]["dst"], i["fields"]["length"]) for i in moves] == expected
            matrix = [i for i in listing if i["name"] in {"MATMUL", "AMATMUL"}]
            expected_matrix = {"keygen": [("AMATMUL", 1)], "encap": [("MATMUL", 4), ("AMATMUL", 3)],
                               "decap": [("MATMUL", 6), ("MATMUL", 4), ("AMATMUL", 3)]}[algorithm]
            assert [(i["name"], i["fields"]["dst"]) for i in matrix] == expected_matrix
            if algorithm == "decap":
                sample_start = next(i["pc"] for i in listing if i["name"] == "ABSORB_BYTE" and i["fields"]["byte"] == 0x96)
                candidates = [i for i in listing if i["name"] == "SQUEEZE" and
                              i["fields"]["ram_index"] == 1 and i["fields"]["sample"] == 0 and
                              i["fields"]["addr"] in (REGIONS["ss_received"].word, REGIONS["ss_reject"].word)]
                assert len(candidates) == 2 and all(i["pc"] < sample_start for i in candidates)
                assert [i["name"] for i in listing[-2:]] == ["CHECK", "SELECT"]
            programs.append(dict(n=n, algorithm=algorithm, instruction_count=len(words)-1,
                                 checkpoints=[i for i in listing if i["name"] in watched]))
    sources = [SOURCE / name for name in ("memory_layout.py", "kem_programs.py", "phase_vectors.py", "hash_program.py")]
    sources += [ROOT / "src/rtl/v3" / name for name in ("Frodo.v", "Memory.v", "defines.vh", "Control/Control.v")]
    return dict(status="PASS", scope="Source layout and macro-order audit, not RTL functional verification",
                generated_local=datetime.now().astimezone().isoformat(timespec="seconds"),
                summary=summary, regions={name: dict(bank=r.bank, word=r.word, words=r.words) for name, r in REGIONS.items()},
                ports=PORTS, descriptors=DESCRIPTORS, programs=programs,
                source_sha256={str(p.relative_to(ROOT)).replace("\\", "/"): hashlib.sha256(p.read_bytes()).hexdigest() for p in sources})


def main():
    if not FONT.is_file() or not BOLD.is_file():
        raise FileNotFoundError("Microsoft YaHei fonts are required for the Chinese reference diagrams")
    audit = audit_sources()
    OUT.mkdir(parents=True, exist_ok=True)
    panels = [render(panel) for panel in PANELS]
    gap = 32
    overview = Image.new("RGB", (panels[0].width, sum(im.height for im in panels) + gap * (len(panels)-1)), "white")
    top = 0
    for im in panels:
        overview.paste(im, (0, top))
        top += im.height + gap
    overview.save(OUT / "overview.png")
    (OUT / "source-check.json").write_text(json.dumps(audit, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    print(json.dumps(dict(status=audit["status"], programs=len(audit["programs"]), output=str(OUT),
                          summary=audit["summary"]), ensure_ascii=False))


if __name__ == "__main__":
    main()
