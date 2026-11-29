"""Lab 1 — Transit Gateway hub + segmentation: architecture infographic.

Run:  uv run --with diagrams python architecture.py   → architecture.png
Content is data (CARDS / ROUTE_TABLES / STEPS / CHECKS …); style lives in the helpers.
"""
import os
from pathlib import Path

import diagrams
from diagrams import Cluster, Diagram, Edge, Node
from diagrams.aws.compute import EC2Instance
from diagrams.aws.general import InternetAlt1
from diagrams.aws.management import SystemsManager
from diagrams.aws.network import (
    InternetGateway, NATGateway, PublicSubnet, PrivateSubnet, RouteTable, TransitGateway,
    TransitGatewayAttachment,
)
from diagrams.aws.security import IAMRole

# ── style ────────────────────────────────────────────────────────────────────────────────────────
FONT, BOLD, MONO = "Noto Sans", "Noto Sans Bold", "DejaVu Sans Mono"
CANVAS, PANEL, NAVY, INK, MUTED = "#EEF1F5", "#FFFFFF", "#1F3A68", "#1B2433", "#5F6B7A"
ROLE = {  # one color per role: (stroke/pill, card tint)
    "main":   ("#2563EB", "#F3F7FF"),
    "hub":    ("#7C3AED", "#F7F3FF"),
    "shared": ("#16A34A", "#F2FBF5"),
    "opt":    ("#EA7A0C", "#FFF8F0"),
    "deny":   ("#DC2626", "#FFF3F3"),
    "mgmt":   ("#64748B", "#F6F7F9"),
}
W = 1880  # full-width rows (header, section 2, footer)
IW = W - 110  # content width inside the section-2 panel
_BASE = Path(diagrams.__file__).resolve().parent.parent


def icon(cls) -> str:
    return str(_BASE / cls._icon_dir / cls._icon)


def esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def txt(s, size=12, color=INK, face=FONT, bold=False):
    s = f"<B>{esc(s)}</B>" if bold else esc(s)
    return f'<FONT FACE="{face}" POINT-SIZE="{size}" COLOR="{color}">{s}</FONT>'


def img_cell(src, size=40, rowspan=1):
    return (f'<TD ROWSPAN="{rowspan}" FIXEDSIZE="TRUE" WIDTH="{size}" HEIGHT="{size}" VALIGN="MIDDLE">'
            f'<IMG SRC="{src}" SCALE="TRUE"/></TD>')


def badge_cell(letter, color, size=40, rowspan=1):
    return (f'<TD ROWSPAN="{rowspan}" FIXEDSIZE="TRUE" WIDTH="{size}" HEIGHT="{size}" BGCOLOR="{color}" '
            f'STYLE="rounded">{txt(letter, 18, "white", BOLD)}</TD>')


def pill(s, color, size=11):
    return (f'<TABLE BORDER="0" CELLBORDER="0" CELLPADDING="3" CELLSPACING="0" STYLE="rounded" BGCOLOR="{color}">'
            f'<TR><TD>{txt(" " + s + " ", size, "white", BOLD)}</TD></TR></TABLE>')


def tag(s, color):  # small inline tag next to a card title
    return (f'<TABLE BORDER="1" CELLBORDER="0" COLOR="{color}" CELLPADDING="1" CELLSPACING="0" STYLE="rounded">'
            f'<TR><TD>{txt(s, 8, color, BOLD)}</TD></TR></TABLE>')


def card(title, lines, role="main", ic=None, letter=None, tagged=None, width=300, rows=None):
    """White rounded card: icon left + bold title + muted fact lines (+ optional table rows)."""
    stroke, tint = ROLE[role]
    bg = "white"  # white cards; role shown by the colored border + pill
    n = 1 + len(lines)
    left = img_cell(ic, rowspan=n) if ic else badge_cell(letter or title[0].upper(), stroke, rowspan=n)
    head = txt(title, 13, INK, BOLD)
    if tagged:
        head = (f'<TABLE BORDER="0" CELLBORDER="0" CELLSPACING="0" CELLPADDING="0"><TR><TD>{head}</TD><TD WIDTH="6"></TD>'
                f'<TD>{tag(tagged, ROLE["opt"][0])}</TD></TR></TABLE>')
    body = "".join(f'<TR><TD ALIGN="LEFT" BALIGN="LEFT">{txt(l, 10, MUTED)}</TD></TR>' for l in lines)
    extra = ""
    if rows:  # route-table rows: (cidr, target, role)
        extra = "".join(
            f'<TR><TD COLSPAN="2" BGCOLOR="{ROLE[r][1]}" CELLPADDING="3">'
            f'<TABLE BORDER="0" CELLBORDER="0" CELLSPACING="0" CELLPADDING="0" WIDTH="{width - 24}"><TR>'
            f'<TD ALIGN="LEFT">{txt(c, 10, ROLE[r][0] if r != "hub" else INK, MONO)}</TD>'
            f'<TD ALIGN="RIGHT">{txt(t, 9, ROLE[r][0] if r != "hub" else MUTED)}</TD></TR></TABLE></TD></TR>'
            for c, t, r in rows)
    return (f'<<TABLE BORDER="1" CELLBORDER="0" COLOR="{stroke if role in ("opt", "deny") else "#D5DBE3"}" STYLE="rounded" '
            f'BGCOLOR="{bg}" CELLPADDING="4" CELLSPACING="2" WIDTH="{width}">'
            f'<TR>{left}<TD ALIGN="LEFT" WIDTH="{width - 60}">{head}</TD></TR>{body}{extra}</TABLE>>')


def node(label_html, **attrs):
    return Node(label_html, shape="plain", margin="0", **attrs)


def group(title, role, **extra):
    stroke, tint = ROLE[role]
    attrs = dict(label=f"<{pill(title, stroke)}>", labelloc="t", labeljust="c", style="dashed,rounded",
                 color=stroke, penwidth="1.6", bgcolor=tint, margin="16", rank="same")
    attrs.update(extra)
    return box(title, attrs)


def box(name, attrs):  # cluster name must be unique; the visible label comes from graph_attr
    return Cluster(name, graph_attr=attrs)


def section_label(num, title, width=None):
    w = f' WIDTH="{width}"' if width else ""
    pad = f' WIDTH="{width - 400}"' if width else ""
    return (f'<<TABLE BORDER="0" CELLBORDER="0" CELLSPACING="0" CELLPADDING="2"{w}><TR>'
            f'<TD FIXEDSIZE="TRUE" WIDTH="30" HEIGHT="30" BGCOLOR="{NAVY}" STYLE="rounded">'
            f'{txt(str(num), 15, "white", BOLD)}</TD>'
            f'<TD WIDTH="10"></TD><TD ALIGN="LEFT">{txt(title, 20, INK, BOLD)}</TD>'
            f'<TD{pad}></TD></TR></TABLE>>')


def flow(a, b, role, dashed=False, constraint=True):
    a >> Edge(color=ROLE[role][0], penwidth="2.0", style="dashed" if dashed else "solid",
              arrowsize="0.8", constraint="true" if constraint else "false") >> b


def header_html(logo, title, subtitle):
    return (f'<<TABLE BORDER="0" CELLBORDER="0" CELLSPACING="0" CELLPADDING="14" BGCOLOR="{NAVY}" STYLE="rounded" WIDTH="{W}">'
            f'<TR><TD WIDTH="64"><TABLE BORDER="0" CELLBORDER="0" BGCOLOR="white" STYLE="rounded" CELLPADDING="6">'
            f'<TR>{img_cell(logo, 52)}</TR></TABLE></TD>'
            f'<TD ALIGN="LEFT" BALIGN="LEFT" WIDTH="{W - 120}">{txt(title, 26, "white", BOLD)}<BR/>'
            f'{txt(subtitle, 13, "#D6E2F5")}</TD></TR></TABLE>>')


def steps_row(steps):
    cells = []
    for i, (name, folder, builds, role) in enumerate(steps, 1):
        c = ROLE[role][0] if role == "opt" else NAVY
        cells.append(
            f'<TD BGCOLOR="{c}" STYLE="rounded" CELLPADDING="10" WIDTH="{IW // len(steps) - 40}" ALIGN="LEFT" BALIGN="LEFT">'
            f'{txt(f"{i}  {name}", 16, "white", BOLD)}  {txt(folder, 10, "#D6E2F5", MONO)}<BR/>'
            f'{txt(builds, 10, "white")}</TD>')
        if i < len(steps):
            cells.append(f'<TD>{txt("▶", 14, MUTED)}</TD>')
    return f'<TABLE BORDER="0" CELLBORDER="0" CELLSPACING="4" CELLPADDING="0"><TR>{"".join(cells)}</TR></TABLE>'


def rules_banner(title, rules):
    body = f'  {txt("•", 12, MUTED)}  '.join(txt(r, 11) for r in rules)
    return (f'<TABLE BORDER="0" CELLBORDER="0" CELLPADDING="10" CELLSPACING="0" STYLE="rounded" BGCOLOR="#E3EAF5" WIDTH="{IW}">'
            f'<TR><TD ALIGN="LEFT" BALIGN="LEFT">{txt(title, 12, NAVY, BOLD)}  {body}</TD></TR></TABLE>')


def checks_row(title, ic, checks):
    per = 4
    rows = []
    for k in range(0, len(checks), per):
        chunk = checks[k:k + per]
        tds = []
        for cid, what, expect, role in chunk:
            stroke, tint = ROLE[role]
            mark = {"shared": "✔", "deny": "✘", "opt": "＝", "mgmt": "✔"}[role]
            tds.append(
                f'<TD BGCOLOR="{tint}" COLOR="{stroke}" BORDER="1" STYLE="rounded" CELLPADDING="7" '
                f'ALIGN="LEFT" BALIGN="LEFT" WIDTH="{(IW - 260) // per}">'
                f'{txt(cid, 11, stroke, BOLD)}  {txt(what, 11, INK, MONO)}<BR/>'
                f'{txt(mark + " " + expect, 11, stroke, BOLD)}</TD>')
        tds += [f'<TD WIDTH="{(IW - 260) // per}"></TD>'] * (per - len(chunk))
        rows.append("".join(tds))
    n = len(rows)
    first = (f'{img_cell(ic, 40, rowspan=n)}'
             f'<TD ROWSPAN="{n}" ALIGN="LEFT" BALIGN="LEFT" WIDTH="150">{txt(title[0], 15, INK, BOLD)}<BR/>'
             f'{txt(title[1], 11, MUTED)}</TD>')
    trs = "".join(f"<TR>{first if i == 0 else ''}{r}</TR>" for i, r in enumerate(rows))
    return (f'<TABLE BORDER="1" CELLBORDER="0" COLOR="{ROLE["shared"][0]}" STYLE="dashed,rounded" CELLSPACING="6" '
            f'CELLPADDING="2" BGCOLOR="white" WIDTH="{IW}">{trs}</TABLE>')


def footer(title, items):
    body = f'   {txt("•", 12, MUTED)}   '.join(txt(i, 11, INK) for i in items)
    return (f'<TABLE BORDER="1" CELLBORDER="0" COLOR="#D5DBE3" STYLE="rounded" CELLPADDING="12" CELLSPACING="0" BGCOLOR="white" WIDTH="{W}">'
            f'<TR><TD ALIGN="LEFT" WIDTH="200">{txt("$ " + title, 17, ROLE["shared"][0], BOLD)}</TD>'
            f'<TD ALIGN="LEFT" BALIGN="LEFT" WIDTH="{W - 320}">{body}</TD></TR></TABLE>')


def section2_html(steps, rules, checks):
    return (f'<<TABLE BORDER="0" CELLBORDER="0" CELLSPACING="0" CELLPADDING="0" WIDTH="{W}">'
            f'<TR><TD HEIGHT="18"></TD></TR>'
            f'<TR><TD><TABLE BORDER="1" CELLBORDER="0" COLOR="#D5DBE3" STYLE="rounded" BGCOLOR="{PANEL}" CELLPADDING="10" '
            f'CELLSPACING="6" WIDTH="{W - 55}">'
            f'<TR><TD ALIGN="LEFT">{section_label(2, "Layered deploy & verification", IW)[1:-1]}</TD></TR>'
            f'<TR><TD ALIGN="LEFT">{steps_row(steps)}</TD></TR>'
            f'<TR><TD ALIGN="LEFT">{rules_banner(*rules)}</TD></TR>'
            f'<TR><TD ALIGN="LEFT">{checks_row(*checks)}</TD></TR>'
            f'</TABLE></TD></TR>'
            f'<TR><TD HEIGHT="14"></TD></TR>'
            f'<TR><TD>{footer(*FOOTER)}</TD></TR></TABLE>>')


# ── content (from 1-vpc … 5-egress *.tf and README.md) ──────────────────────────────────────────
HEADER = ("AWS Network Lab 1 — Transit Gateway Hub & Segmentation",
          "3 VPCs (shared hub · prod · dev) through one Transit Gateway; prod ⊥ dev enforced by two TGW route "
          "tables; optional centralized egress via one NAT in shared; optional TGW peering to a 2nd region · ap-southeast-1")

STEPS = [  # (name, folder, builds, role)
    ("VPC", "1-vpc/", "3 VPCs · public subnet · IGW · RT · SG", "main"),
    ("TGW", "2-tgw/", "TGW · 3 attachments · 2 RTs · 10/8 routes", "main"),
    ("SSM", "3-ssm/", "IAM role + instance profile", "main"),
    ("EC2", "4-ec2/", "3 test hosts · t4g.micro · AL2023", "main"),
    ("Egress", "5-egress/  optional", "NAT + spoke private subnets", "opt"),
    ("Region2", "6-region2-peering/  optional", "VPC+TGW in ap-northeast-1 · peering · static routes", "opt"),
]
RULES = ("Invariants:", [
    "TGW default RT association + propagation disabled",
    "prod ⊥ dev: spoke-rt learns shared only",
    "SG: ICMP from 10.0.0.0/8",
    "no SSH — SSM only",
    "egress off by default (enable_egress=false)",
    "peering off by default (enable_peering=false) · no propagation, static route only",
])
CHECKS = (("Verify", "via SSM sessions"), icon(SystemsManager), [
    ("T0", "describe-instance-information", "3 hosts Online", "mgmt"),
    ("T1", "shared → prod, shared → dev", "ping 0% loss", "shared"),
    ("T2", "prod → shared, dev → shared", "ping 0% loss", "shared"),
    ("T3", "prod → dev", "100% loss (by design)", "deny"),
    ("T4", "dev → prod", "100% loss (symmetric)", "deny"),
    ("T5", "spoke-rt routes", "only 10.0.0.0/16 · shared-rt = prod + dev", "shared"),
    ("T6", "spoke-private → curl checkip", "IP == NAT EIP (egress on)", "opt"),
    ("T7", "shared → region2 (peering)", "ping 0% loss (peering on)", "opt"),
])
FOOTER = ("Cost & teardown", [
    "TGW ≈ $0.05/attachment-h × 3 + data",
    "3× t4g.micro ≈ $0.025/h",
    "3× public IPv4 ≈ $0.015/h",
    "+ region2 (optional): 1 more TGW + peering attachment + t4g.micro",
    "≈ $0.19/h (core) → ./teardown.sh when done",
])

# ── diagram ──────────────────────────────────────────────────────────────────────────────────────
OUT = os.path.splitext(os.path.basename(__file__))[0]
graph_attr = dict(
    rankdir="LR", splines="ortho", newrank="true", bgcolor=CANVAS, pad="0.5", nodesep="0.35",
    ranksep="0.9", fontname=FONT, label=header_html(icon(TransitGateway), *HEADER), labelloc="t",
    labeljust="c", compound="true", outputorder="edgesfirst",
)

with Diagram("", filename=OUT, outformat="png", show=False, direction="LR", graph_attr=graph_attr,
             node_attr=dict(fontname=FONT, fixedsize="false", width="0", height="0", style="", labelloc="c"), edge_attr=dict(fontname=FONT)):
    # section-1 label = title + a plain-text legend line (no box) so the arrows/colors are explained
    sep = txt("      ", 11, MUTED)
    LEGEND = (
        txt("Legend:  ", 11, INK, bold=True)
        + txt("──▶ traffic path", 11, INK) + sep
        + txt("╌╌ blocked · no route (prod ⊥ dev)", 11, ROLE["deny"][0], bold=True) + sep
        + txt("╌╌ optional (egress · region2 peering)", 11, ROLE["opt"][0], bold=True) + sep
        + txt("RT", 11, ROLE["hub"][0], bold=True) + txt(" = route table", 11, MUTED) + sep
        + txt("main", 11, ROLE["main"][0], bold=True) + txt(" · ", 11, MUTED)
        + txt("hub", 11, ROLE["hub"][0], bold=True) + txt(" · ", 11, MUTED)
        + txt("shared", 11, ROLE["shared"][0], bold=True) + txt(" · ", 11, MUTED)
        + txt("optional", 11, ROLE["opt"][0], bold=True) + txt(" · ", 11, MUTED)
        + txt("mgmt", 11, ROLE["mgmt"][0], bold=True))
    sec1_label = (f'<<TABLE BORDER="0" CELLBORDER="0" CELLSPACING="0" CELLPADDING="2" WIDTH="{W - 16}">'
                  f'<TR><TD ALIGN="LEFT">{section_label(1, "Topology & traffic flow", W - 16)[1:-1]}</TD></TR>'
                  f'<TR><TD ALIGN="LEFT" BALIGN="LEFT">{LEGEND}</TD></TR></TABLE>>')
    # invisible wrapper: its bottom label carries every full-width row (section 2 + footer)
    with box("wrapper", dict(label=section2_html(STEPS, RULES, CHECKS), labelloc="b",
                                     labeljust="c", pencolor="transparent", bgcolor="transparent", margin="0")):
        with box("section1", dict(label=sec1_label,
                                         labelloc="t", labeljust="l", style="rounded", color="#D5DBE3",
                                         bgcolor=PANEL, margin="22")):
            # column 1 — spoke VPCs (flat cards; prod ⊥ dev shown as the red dashed edge below)
            with group("Spoke VPCs · prod + dev", "main"):
                prod = node(card("prod · 10.1.0.0/16", ["t4g.micro · AL2023"], "main", icon(EC2Instance),
                                 rows=[("10.1.0.0/24", "public subnet · AZ a", "main"),
                                       ("0.0.0.0/0", "→ Internet Gateway", "main"),
                                       ("10.0.0.0/8", "→ TGW attachment", "main")]))
                prod_p = node(card("prod-private · 10.1.100.0/24", ["no public IP"], "opt", icon(EC2Instance),
                                   tagged="OPTIONAL", rows=[("10.1.100.0/24", "private subnet · AZ a", "opt"),
                                                            ("0.0.0.0/0", "→ TGW (egress)", "opt")]))
                dev = node(card("dev · 10.2.0.0/16", ["t4g.micro · AL2023"], "main", icon(EC2Instance),
                                rows=[("10.2.0.0/24", "public subnet · AZ a", "main"),
                                      ("0.0.0.0/0", "→ Internet Gateway", "main"),
                                      ("10.0.0.0/8", "→ TGW attachment", "main")]))
                dev_p = node(card("dev-private · 10.2.100.0/24", ["no public IP"], "opt", icon(EC2Instance),
                                  tagged="OPTIONAL", rows=[("10.2.100.0/24", "private subnet · AZ a", "opt"),
                                                           ("0.0.0.0/0", "→ TGW (egress)", "opt")]))
            # column 2 — transit gateway
            with group("Transit Gateway · default RT assoc/prop disabled", "hub"):
                tgw = node(card("TGW hub", ["attachments — one ENI per VPC:"], "hub", icon(TransitGateway),
                                width=300, rows=[("prod attachment", "ENI in prod public subnet", "main"),
                                                  ("dev attachment", "ENI in dev public subnet", "main"),
                                                  ("shared attachment", "ENI in TGW subnet 255.0/24", "shared"),
                                                  ("peering (region2)", "requester · accepter ap-northeast-1", "opt")]))
                spoke_rt = node(card("spoke-rt", ["assoc: prod, dev"], "hub", letter="RT", width=300,
                                     rows=[("10.0.0.0/16", "shared · propagated", "hub"),
                                           ("0.0.0.0/0", "shared · static (egress)", "opt")]))
                shared_rt = node(card("shared-rt", ["assoc: shared, peering attachment"], "hub", letter="RT", width=300,
                                      rows=[("10.1.0.0/16", "prod · propagated", "hub"),
                                            ("10.2.0.0/16", "dev · propagated", "hub"),
                                            ("10.99.0.0/16", "region2 · static (peering)", "opt")]))

            # column 3 — shared hub VPC
            with group("VPC shared · 10.0.0.0/16 · hub", "shared"):
                tgw_sub = node(card("TGW subnet", ["dedicated — ENI for the shared attachment"], "shared",
                                    icon(TransitGatewayAttachment),
                                    rows=[("10.0.255.0/24", "attachment subnet · AZ a", "shared"),
                                          ("0.0.0.0/0", "→ NAT Gateway (egress)", "opt")]))
                shared = node(card("shared", ["t4g.micro · AL2023 · reaches prod + dev"], "shared",
                                    icon(EC2Instance),
                                    rows=[("10.0.0.0/24", "public subnet · AZ a", "shared"),
                                          ("0.0.0.0/0", "→ Internet Gateway", "shared"),
                                          ("10.0.0.0/8", "→ TGW attachment", "shared")]))
                nat = node(card("NAT Gateway", ["in public 10.0.0.0/24 + EIP", "one egress for all spokes"],
                                "opt", icon(NATGateway), tagged="OPTIONAL"))

            # column 4 — internet
            with group("Internet · external", "opt"):
                igw = node(card("Internet Gateway", ["shared VPC (each VPC has one", "for SSM via public IP)"],
                                "opt", icon(InternetGateway), width=300))
                inet = node(card("Internet", ["checkip.amazonaws.com", "sees the NAT EIP"], "opt",
                                 icon(InternetAlt1), width=300))

            # column 5 — management
            with group("Management", "mgmt"):
                ssm = node(card("SSM Session Manager", ["test access to all hosts", "no SSH, no key pair"],
                                "mgmt", icon(SystemsManager), width=300))
                role = node(card("net-lab-ssm", ["IAM role + instance profile",
                                                 "AmazonSSMManagedInstanceCore"], "mgmt", icon(IAMRole),
                                 width=300))

            # column 6 — region 2, peered to the hub's shared-rt (optional)
            with group("Region 2 · ap-northeast-1 · optional", "opt"):
                region2_tgw = node(card("TGW region2", ["attachments:"],
                                        "opt", icon(TransitGateway), width=300,
                                        rows=[("VPC attachment", "ENI in region2 public subnet", "opt"),
                                              ("peering accepter", "pairs with home TGW peering", "opt")]))
                region2_rt = node(card("region2-rt", ["assoc: VPC attachment, peering accepter"],
                                       "opt", letter="RT", width=300,
                                       rows=[("10.0.0.0/16", "home shared · static (peering)", "opt")]))
                region2 = node(card("region2 · 10.99.0.0/16", ["t4g.micro · AL2023"], "opt",
                                    icon(EC2Instance), width=300, tagged="OPTIONAL",
                                    rows=[("10.99.0.0/24", "public subnet · AZ a", "opt"),
                                          ("0.0.0.0/0", "→ Internet Gateway", "opt"),
                                          ("10.0.0.0/8", "→ TGW attachment", "opt")]))

            # main path: spokes ↔ hub (10/8 → TGW)
            flow(prod, tgw, "main")
            flow(dev, tgw, "main")
            # segmentation: prod ⊥ dev — red dashed relation (no route; spoke-rt learns shared only)
            prod >> Edge(color=ROLE["deny"][0], style="dashed", penwidth="2.0", dir="both",
                         constraint="false") >> dev
            flow(tgw, tgw_sub, "hub")
            flow(tgw_sub, shared, "shared")
            # optional egress path
            flow(prod_p, spoke_rt, "opt", dashed=True)
            flow(dev_p, spoke_rt, "opt", dashed=True)
            flow(spoke_rt, tgw_sub, "opt", dashed=True)
            flow(tgw_sub, nat, "opt", dashed=True, constraint=False)
            flow(nat, igw, "opt", dashed=True)
            flow(igw, inet, "opt", dashed=True, constraint=False)
            # optional TGW peering to region2 — static route only, no propagation (shared_rt /
            # region2-rt rows above carry the actual route; this edge is the attachment path)
            flow(tgw, region2_tgw, "opt", dashed=True, constraint=False)
            flow(region2_tgw, region2, "opt", dashed=True)
            # column ordering only: within a rank=same column (LR) a flat edge a → b puts b ABOVE a,
            # so each list below is written top → bottom and wired in reverse.
            for col in [[prod, dev, prod_p, dev_p], [tgw, spoke_rt, shared_rt],
                        [nat, tgw_sub, shared], [ssm, role], [region2_tgw, region2_rt, region2]]:
                for upper, lower in zip(col, col[1:]):
                    lower >> Edge(style="invis") >> upper
            igw >> Edge(style="invis") >> ssm
