"""Build fig1_system.drawio -- IEEEtran two-column Fig. 1, 7.16 x 3.18 in.

    python fig1_system.py fig1_system.drawio
    "C:\\Program Files\\draw.io\\draw.io.exe" -x -f pdf -o fig1_system.pdf fig1_system.drawio
    "C:\\Program Files\\draw.io\\draw.io.exe" -x -f png --width 2148 -o fig1_system.png fig1_system.drawio

(_build.py runs all three steps and stamps the PNG at 300 dpi;
 _check.py audits the exported PDF against this module's geometry.)

Geometry is in 1/100 in (draw.io page units, 716 x 318 = 7.16 x 3.18 in).
Page scale: 100 units = 1 in = 72 pt, i.e. 0.72 pt per unit.  draw.io rounds
the exported page up to whole points, which costs 0.07 % of glyph size, so
font sizes are divided by PT = 0.7126 instead of 0.72; that puts a requested
7 pt at 7.04 pt in the PDF, still inside the 7-9 pt band.

Colour is semantic and only three hues:
  #333333 neutral structure and text, #999999 secondary structure,
  #1F6FB4 link budget, #C2571A receiver budget.
Strokes 0.77 / 0.90 / 1.00 pt, all inside the 0.75-1.00 pt band.

Panel (a) system model, left to right:
  camera stack -> one message per frame -> record strip (r B | 16 B) + fields
  -> gateway (link stage --FIFO--> receiver stage) -> fused scene,
  the two budget badges and the capacity criterion under the stages, the
  design variables in the top-right corner.
Panel (b) technical route: four equal blocks joined by arrows, a title above
each block, the quantitative kernel inside, one or two lines under it.
"""
import re
import sys

from PIL import ImageFont

W, H = 716.0, 268.0            # 0.01 in units

DARK = "#333333"
GREY = "#999999"
BLUE = "#1F6FB4"
ORANGE = "#C2571A"
WHITE = "#FFFFFF"

PT = 0.7126                    # pt per page unit, calibrated on the export
LW_GROUP = 0.77 / PT           # panel / gateway frames
LW_STAGE = 0.90 / PT           # stage frames
LW_NODE = 1.00 / PT            # chips, badges, arrows

REG = r"C:\Windows\Fonts\times.ttf"
IT = r"C:\Windows\Fonts\timesi.ttf"
_cache = {}


def _font(path, pt):
    key = (path, round(pt, 2))
    if key not in _cache:
        _cache[key] = ImageFont.truetype(path, int(round(pt * 100 / 72 * 10)))
    return _cache[key]


def measure_html(s, pt):
    """Width of an html=1 label, in page units (sub/sup run at 0.72 x)."""
    total, italic, small, pos = 0.0, False, 0, 0
    for m in re.finditer(r"<(/?)(i|b|sub|sup)>", s):
        total += _chunk_width(s[pos:m.start()], pt, italic, small)
        tag, close = m.group(2), m.group(1) == "/"
        if tag in ("i", "b"):
            italic = not close
        else:
            small += -1 if close else 1
        pos = m.end()
    total += _chunk_width(s[pos:], pt, italic, small)
    return total


def _chunk_width(chunk, pt, italic, small):
    if not chunk:
        return 0.0
    size = pt * (0.72 if small else 1.0)
    return _font(IT if italic else REG, size).getlength(chunk) / 10.0


def escape(s):
    return (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
             .replace('"', "&quot;"))


class Fig:
    def __init__(self):
        self.cells, self.edges = [], []
        self.manifest = []
        self.boxes = {}

    def rect(self, cid, x, y, w, h, stroke=DARK, fill=WHITE, lw=LW_NODE,
             dash=None, text=None, size=7, color=DARK, bold=False,
             align="center", valign="middle", spacing=None):
        style = ["rounded=0", "whiteSpace=nowrap", "html=1",
                 f"strokeColor={stroke}", f"strokeWidth={lw:g}", f"fillColor={fill}"]
        if dash:
            style.append(f"dashed=1;dashPattern={dash}")
        if spacing is not None:
            style.append(f"spacing={spacing}")
        if text is not None:
            style += [f"fontFamily=Times New Roman;fontSize={size / PT:.3f}",
                      f"fontColor={color}", f"align={align};verticalAlign={valign}"]
            if bold:
                style.append("fontStyle=1")
            self.manifest.append(dict(id=cid, x=x, y=y, w=w, h=h, text=text,
                                      size=size, owner=cid))
        self.boxes[cid] = (x, y, w, h)
        self.cells.append((cid, ";".join(style) + ";", x, y, w, h,
                           text if text is not None else ""))

    def text(self, cid, x, y, txt, size=7, color=DARK, align="left", bold=False,
             width=None, h=None):
        w = width if width is not None else measure_html(txt, size) + 2.0
        hh = h if h is not None else size / PT * 1.35
        style = ["text", "html=1", "whiteSpace=nowrap", "spacing=0",
                 f"fontFamily=Times New Roman;fontSize={size / PT:.3f}",
                 f"fontColor={color}", f"align={align};verticalAlign=middle"]
        if bold:
            style.append("fontStyle=1")
        self.cells.append((cid, ";".join(style) + ";", x, y, w, hh, txt))
        self.manifest.append(dict(id=cid, x=x, y=y, w=w, h=hh, text=txt,
                                  size=size, owner=None))

    def line(self, cid, pts, color=DARK, lw=LW_NODE, arrow=False, arrow_size=4.0):
        style = [f"strokeColor={color}", f"strokeWidth={lw:g}", "rounded=0", "html=1"]
        if arrow:
            style += [f"endArrow=classic;endSize={arrow_size:g}", "endFill=1",
                      "startArrow=none"]
        else:
            style += ["endArrow=none", "startArrow=none"]
        self.edges.append((cid, ";".join(style) + ";", pts))

    def to_xml(self):
        L = ['<mxfile host="drawio" agent="dsh" version="32.6.10" type="device">',
             '  <diagram id="fig1" name="fig1">',
             f'    <mxGraphModel dx="900" dy="600" grid="0" gridSize="10" guides="0" '
             f'tooltips="0" connect="0" arrows="0" fold="0" page="1" pageScale="1" '
             f'pageWidth="{W:.0f}" pageHeight="{H:.0f}" math="0" shadow="0">',
             "      <root>",
             '        <mxCell id="0"/>',
             '        <mxCell id="1" parent="0"/>']
        for cid, style, x, y, w, h, txt in self.cells:
            L.append(f'        <mxCell id="{cid}" value="{escape(txt)}" style="{style}" '
                     f'vertex="1" parent="1">')
            L.append(f'          <mxGeometry x="{x:g}" y="{y:g}" width="{w:g}" '
                     f'height="{h:g}" as="geometry"/>')
            L.append("        </mxCell>")
        for cid, style, pts in self.edges:
            L.append(f'        <mxCell id="{cid}" value="" style="{style}" edge="1" parent="1">')
            L.append('          <mxGeometry relative="1" as="geometry">')
            L.append(f'            <mxPoint x="{pts[0][0]:g}" y="{pts[0][1]:g}" as="sourcePoint"/>')
            L.append(f'            <mxPoint x="{pts[-1][0]:g}" y="{pts[-1][1]:g}" as="targetPoint"/>')
            L.append("          </mxGeometry>")
            L.append("        </mxCell>")
        L += ["      </root>", "    </mxGraphModel>", "  </diagram>", "</mxfile>"]
        return "\n".join(L) + "\n"


# ===========================================================================
def panel_a(f):
    """System model, y 4..184."""
    f.text("a_lbl", 6, 4, "(a)", 8, DARK, "left", bold=True, width=22, h=13)
    f.text("cam_lbl", 30, 4, "<i>N</i><sub>cam</sub> camera nodes", 8, DARK,
           "left", width=104, h=13)

    RAMP = [(DARK, LW_NODE), (DARK, 0.85 / PT), (GREY, LW_NODE), (GREY, 0.85 / PT)]
    CX, CY = 6.0, 36.0
    for i in range(len(RAMP) - 1, -1, -1):
        col, lw = RAMP[i]
        f.rect(f"cam{i}", CX + 4.0 * i, CY - 4.0 * i, 96, 30,
               stroke=col, fill=WHITE, lw=lw, dash="3 2" if i == 3 else None)
    f.text("cam_t1", CX, 38, "camera node", 8, DARK, "center", width=96, h=12)
    f.text("cam_t2", CX, 50, "detector", 7, DARK, "center", width=96, h=12)
    f.text("cam_ell", 117, 24, "\u2026", 8, DARK, "left", width=10, h=13)

    f.text("msg_lbl", 134, 22, "one object-list message per frame: "
           "<i>n</i> records, <i>r</i> + 16 B each", 7.5, DARK, "left",
           width=264, h=13)
    f.line("a_msg", [(134, 46), (390, 46)], arrow=True, arrow_size=4.2)

    RX, RY = 398.0, 38.0
    # Four layers, matching the depth of the camera stack above: the strip
    # stands for the n records of one message, and a three-deep pile beside a
    # four-deep one reads as two different counts.
    for i in (3, 2, 1, 0):
        f.rect(f"rec{i}", RX + 6.0 * i, RY - 3.5 * i, 58, 16,
               stroke=RAMP[i][0], fill=WHITE, lw=RAMP[i][1],
               dash="3 2" if i == 3 else None)
    f.line("rec_div", [(RX + 29, RY), (RX + 29, RY + 16)], lw=LW_STAGE)
    f.text("rec_p", RX, RY, "<i>r</i> B", 7, DARK, "center", width=29, h=16)
    f.text("rec_e", RX + 29, RY, "16 B", 7, DARK, "center", width=29, h=16)
    f.text("rec_ell", 480, 34, "\u2026", 8, DARK, "left", width=10, h=13)
    f.text("rec_n", 492, 36, "<i>n</i> records", 7, DARK, "left", width=52, h=13)

    f.text("fld", 134, 68, "fields: identity \u00b7 position \u00b7 velocity \u00b7 "
           "extent \u00b7 class \u00b7 confidence \u00b7 age \u00b7 existence status",
           7, DARK, "left", width=420, h=14)

    f.rect("dv", 566, 4, 140, 60, stroke=GREY, fill=WHITE, lw=LW_GROUP)
    f.text("dv_h", 572, 4.5, "design variables", 7, DARK, "left", bold=True,
           width=128, h=11)
    f.text("dv1", 572, 16.5, "<i>N</i><sub>cam</sub> cameras", 7, DARK, "left",
           width=66, h=14)
    f.text("dv4", 642, 16.5, "<i>r</i> B payload", 7, DARK, "left", width=58, h=14)
    f.text("dv2", 572, 30.5, "<i>f</i> Hz", 7, DARK, "left", width=66, h=14)
    f.text("dv5", 642, 30.5, "<i>C</i> cores", 7, DARK, "left", width=58, h=14)
    f.text("dv3", 572, 44.5, "<i>n</i> objects/camera", 7, DARK, "left",
           width=128, h=14)

    f.rect("gw", 6, 86, 606, 78, stroke=GREY, fill=WHITE, lw=LW_GROUP)
    f.text("gw_t", 14, 88, "gateway", 8, DARK, "left", bold=True, width=60, h=13)
    f.text("gw_s", 80, 88, "single core \u00b7 FIFO \u00b7 store-and-forward", 7,
           DARK, "left", width=200, h=13)

    f.rect("link", 13, 104, 240, 56, stroke=DARK, fill=WHITE, lw=LW_STAGE)
    f.text("link_h", 20, 106, "link", 8, DARK, "left", bold=True, width=34, h=13)
    f.rect("link_chip", 118, 107, 130, 14, stroke=DARK, fill=WHITE,
           lw=LW_NODE, text="100BASE-T1 | 1000BASE-T1", size=7, spacing=1)
    f.text("link_st", 20, 122, "service time = <i>b</i>(<i>n</i>)/"
           "<i>R</i><sub>link</sub>", 8, DARK, "left", width=180, h=15)
    f.text("link_r", 20, 138, "<i>R</i><sub>link</sub> = 0.90 \u00d7 line rate", 7,
           DARK, "left", width=150, h=14)

    f.line("a_fifo", [(256, 132), (286, 132)], arrow=True, arrow_size=4.0)
    f.text("fifo", 258, 118, "FIFO", 7, DARK, "left", width=28, h=13)

    f.rect("rcv", 288, 104, 318, 56, stroke=DARK, fill=WHITE, lw=LW_STAGE)
    f.text("rcv_h", 296, 106, "receiver", 8, DARK, "left", bold=True, width=54,
           h=13)
    f.text("rcv_s", 352, 106, "service time = <i>S</i>(<i>n</i>) (measured)", 8,
           DARK, "left", width=210, h=13)
    chips = [("dsr", 296, "deserialise"), ("asc", 366, "associate"),
             ("upd", 434, "update")]
    for cid, x0, txt in chips:
        f.rect("c_" + cid, x0, 120, 58, 14, stroke=DARK, fill=WHITE,
               lw=LW_NODE, text=txt, size=7, spacing=1)
    f.line("a_dsr", [(354, 127), (366, 127)], arrow=True, arrow_size=3.6)
    f.line("a_asc", [(424, 127), (434, 127)], arrow=True, arrow_size=3.6)
    f.text("rcv_c", 296, 135, "codec: JSON | fixed-layout binary", 7, DARK,
           "left", width=190, h=12)
    f.text("rcv_a", 296, 147, "association: global greedy | 5 m spatial hash", 7,
           DARK, "left", width=250, h=12)

    f.rect("bud_link", 13, 168, 200, 18, stroke=BLUE, fill=WHITE, lw=LW_STAGE)
    f.text("bl_t", 13, 168, "<i>u</i><sub>link</sub> = <i>N</i><sub>cam</sub> "
           "<i>f</i> <i>b</i>(<i>n</i>)/<i>R</i><sub>link</sub>", 8, BLUE,
           "center", width=200, h=18)
    f.rect("bud_recv", 406, 168, 200, 18, stroke=ORANGE, fill=WHITE, lw=LW_STAGE)
    f.text("br_t", 406, 168, "<i>\u03c1</i><sub>recv</sub> = <i>N</i><sub>cam</sub> "
           "<i>f</i> <i>S</i>(<i>n</i>)/<i>C</i>", 8, ORANGE, "center",
           width=200, h=18)
    f.text("crit", 222, 170, "capacity when max(<i>u</i><sub>link</sub>, "
           "<i>\u03c1</i><sub>recv</sub>) \u2265 1", 7, DARK, "center",
           width=176, h=14)

    f.rect("fused", 622, 120, 88, 38, stroke=DARK, fill=WHITE, lw=LW_STAGE)
    f.text("fu_t1", 622, 124, "fused", 8, DARK, "center", width=88, h=15)
    f.text("fu_t2", 622, 139, "scene", 8, DARK, "center", width=88, h=15)
    f.line("a_out", [(606, 139), (622, 139)], arrow=True, arrow_size=4.0)


def panel_b(f):
    """Technical route, y 190..264."""
    f.text("b_lbl", 6, 192, "(b)", 8, DARK, "left", bold=True, width=22, h=13)

    xs = [30.0, 205.0, 380.0, 555.0]
    BW, GAP = 155.0, 20.0
    blocks = [
        ("Workload",
         ("nuScenes 204,894", "camera views"),
         ("per-camera object count", "548-image pass (bias sign)")),
        ("Measured cost",
         ("3 receivers \u00d7 3 hosts", "\u00d7 8 sizes \u00d7 800 reps"),
         ("\u2192 <i>S</i>(<i>n</i>) curve", "")),
        ("Inversion",
         ("<i>n</i><sup>*</sup> = <i>S</i><sup>\u22121</sup>(<i>C</i>/(<i>N</i><sub>cam</sub><i>f</i>))",
          "<i>N</i><sup>*</sup> = <i>C</i>/(<i>f</i> <i>S</i>(<i>n</i>))"),
         ("exponent <i>\u03b3</i>", "")),
        ("Verdict",
         ("implementation-invariant", "below <i>n</i><sup>*</sup>"),
         ("dependent above", "host margin <i>R</i> = 1/<i>\u03c1</i>")),
    ]
    for i, (title, head, tail) in enumerate(blocks):
        x0 = xs[i]
        f.text(f"pb{i}_t", x0, 192, title, 7.5, DARK, "left", bold=True,
               width=BW, h=12)
        f.rect(f"pb{i}", x0, 204, BW, 34, stroke=DARK, fill=WHITE, lw=LW_STAGE)
        for j, ln in enumerate(head):
            if ln:
                f.text(f"pb{i}_h{j}", x0, 205 + 16 * j, ln, 7, DARK, "center",
                       width=BW, h=16)
        for j, ln in enumerate(tail):
            if ln:
                f.text(f"pb{i}_d{j}", x0, 240 + 12 * j, ln, 7, DARK, "center",
                       width=BW, h=12)
        if i < 3:
            f.line(f"pb_arr{i}", [(x0 + BW + 2.0, 221), (x0 + BW + GAP - 2.0, 221)],
                   arrow=True, arrow_size=4.2)


def build():
    f = Fig()
    f.rect("bg", 0, 0, W, H, stroke="none", fill=WHITE, lw=0)
    panel_a(f)
    panel_b(f)
    return f


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "fig1_system.drawio"
    fig = build()
    with open(out, "w", encoding="utf-8") as fh:
        fh.write(fig.to_xml())
    print("wrote", out, "cells:", len(fig.cells), "edges:", len(fig.edges),
          "text cells:", len(fig.manifest))
