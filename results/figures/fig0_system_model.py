"""Build fig0_system_model.drawio -- IEEE single-column system model (Fig. 1).

    python fig0_system_model.py fig0_system_model.drawio
    "C:\\Program Files\\draw.io\\draw.io.exe" -x -f pdf -o fig0_system_model.pdf fig0_system_model.drawio
    "C:\\Program Files\\draw.io\\draw.io.exe" -x -f png --width 2100 -o fig0_system_model.png fig0_system_model.drawio

(_fig0_build.py runs all three steps and stamps the PNG at 600 dpi;
_fig0_check.py audits the exported PDF against this module's geometry.)

Geometry is in 1/100 in (draw.io page units, 350 x 338 = 3.50 x 3.38 in).
Page scale: 350 units -> 252 pt, i.e. 0.72 pt per unit.
Text: Times New Roman, 8 pt body / 7 pt labels.  Strokes: 0.5 / 0.75 / 0.9 pt.
Colour: #333333 structure, #999999 stacks+groups, #0072B2 link budget,
        #D55E00 receiver budget.  Nothing else.

Three bands, one idea per band:
  band 1  camera stack -> record stack (4 tiles, dark -> light) + field list
  band 2  gateway: link stage -> FIFO -> receiver stage; every stage is a frame
          that owns inner chips, so depth comes from containment, not bold type
  band 3  (bottom of the gateway) two parallel budget bars + capacity criterion

The link stage carries a second, smaller motif on its left: a frame clock.
One horizontal #999 axis (the frame period 1/f) with three ticks, each tick
carrying the same two-card dark->light stack used above, then an ellipsis.
It says in one glance what the rest of the figure assumes: one message per
frame, the message repeats at f.  No measurement value appears in it.

Stack motif (used twice): four frames offset up-right, ink density falling
monotonically  #333/0.9 -> #333/0.6 -> #999/0.75 -> #999/0.5 (dashed on the
camera stack, which stands for the cameras that are not drawn).
"""
import re
import sys

from PIL import ImageFont

W, H = 350.0, 338.0            # 0.01 in units (draw.io: 100 units = 1 in)

BLUE = "#0072B2"
VERM = "#D55E00"
DARK = "#333333"
GREY = "#999999"
WHITE = "#FFFFFF"

SCALE = 0.7158                 # font-size / stroke-width units per pt
LW_GROUP = 0.50 / SCALE        # outer group frame   (#999)
LW_STAGE = 0.75 / SCALE        # stage frame         (#333)
LW_NODE = 0.90 / SCALE         # content frame       (#333, innermost)

REG = r"C:\Windows\Fonts\times.ttf"
IT = r"C:\Windows\Fonts\timesi.ttf"
_cache = {}


def _font(path, pt):
    key = (path, round(pt, 2))
    if key not in _cache:
        _cache[key] = ImageFont.truetype(path, int(round(pt * 100 / 72 * 10)))
    return _cache[key]


def measure_html(s, pt):
    """Width of an html=1 label, in page units."""
    total, italic, sub, pos = 0.0, False, 0, 0
    for m in re.finditer(r"<(/?)(i|b|sub|sup)>", s):
        total += _chunk_width(s[pos:m.start()], pt, italic, sub)
        tag, close = m.group(2), m.group(1) == "/"
        if tag in ("i", "b"):
            italic = not close
        else:
            sub += -1 if close else 1
        pos = m.end()
    total += _chunk_width(s[pos:], pt, italic, sub)
    return total


def _chunk_width(chunk, pt, italic, sub):
    if not chunk:
        return 0.0
    size = pt * (0.72 if sub else 1.0)
    return _font(IT if italic else REG, size).getlength(chunk) / 10.0


def escape(s):
    return (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
             .replace('"', "&quot;"))


class Fig:
    def __init__(self):
        self.cells, self.edges = [], []
        self.manifest = []          # text cells + their owner, for the audit
        self.boxes = {}             # id -> (x, y, w, h)

    # ---------------------------------------------------------------- shapes
    def rect(self, cid, x, y, w, h, stroke=DARK, fill=WHITE, lw=LW_NODE, dash=None,
             text=None, size=8, color=DARK, bold=False, align="center",
             valign="middle", spacing=None):
        style = ["rounded=0", "whiteSpace=nowrap", "html=1",
                 f"strokeColor={stroke}", f"strokeWidth={lw:g}", f"fillColor={fill}"]
        if dash:
            style.append(f"dashed=1;dashPattern={dash}")
        if spacing is not None:
            style.append(f"spacing={spacing}")
        if text is not None:
            style += [f"fontFamily=Times New Roman;fontSize={size/SCALE:.3f}",
                      f"fontColor={color}", f"align={align};verticalAlign={valign}"]
            if bold:
                style.append("fontStyle=1")
            self.manifest.append(dict(id=cid, x=x, y=y, w=w, h=h, kind="label",
                                      text=text, owner=cid))
        self.boxes[cid] = (x, y, w, h)
        self.cells.append((cid, ";".join(style) + ";", x, y, w, h,
                           text if text is not None else ""))

    def text(self, cid, x, y, txt, size=7, color=DARK, align="left", bold=False,
             width=None, h=None, owner=None):
        w = width if width is not None else measure_html(txt, size) + 2.0
        hh = h if h is not None else size * 100 / 72 * 1.35
        style = ["text", "html=1", "whiteSpace=nowrap", "spacing=0",
                 f"fontFamily=Times New Roman;fontSize={size/SCALE:.3f}",
                 f"fontColor={color}", f"align={align};verticalAlign=middle"]
        if bold:
            style.append("fontStyle=1")
        self.cells.append((cid, ";".join(style) + ";", x, y, w, hh, txt))
        self.manifest.append(dict(id=cid, x=x, y=y, w=w, h=hh, kind="text",
                                  text=txt, owner=owner))

    def line(self, cid, pts, color=DARK, lw=LW_NODE, arrow=False, arrow_size=3.0):
        style = [f"strokeColor={color}", f"strokeWidth={lw:g}", "rounded=0", "html=1"]
        if arrow:
            style += [f"endArrow=classic;endSize={arrow_size:g}", "endFill=1",
                      "startArrow=none"]
        else:
            style += ["endArrow=none", "startArrow=none"]
        self.edges.append((cid, ";".join(style) + ";", pts))

    # ------------------------------------------------------------------- xml
    def to_xml(self):
        L = ['<mxfile host="drawio" agent="dsh" version="32.6.10" type="device">',
             '  <diagram id="fig0" name="fig0">',
             f'    <mxGraphModel dx="700" dy="680" grid="0" gridSize="10" guides="0" '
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
            if len(pts) > 2:
                arr = " ".join(f'<mxPoint x="{px:g}" y="{py:g}"/>' for px, py in pts[1:-1])
                L.append(f'            <Array as="points">{arr}</Array>')
            L.append("          </mxGeometry>")
            L.append("        </mxCell>")
        L += ["      </root>", "    </mxGraphModel>", "  </diagram>", "</mxfile>"]
        return "\n".join(L) + "\n"


# ===========================================================================
def build():
    f = Fig()
    f.rect("bg", 0, 0, W, H, stroke="none", fill=WHITE, lw=0)

    # four-step ink ramp: dark, mid, light, faintest (dashed on the camera)
    RAMP = [(DARK, LW_NODE, None), (DARK, 0.60 / SCALE, None),
            (GREY, 0.75 / SCALE, None), (GREY, 0.50 / SCALE, "3 2")]

    # ------------------------------------------------------------- band 1
    f.text("cam_lbl", 6, 6, "<i>N</i><sub>cam</sub> camera nodes", 7, DARK,
           "left", width=78)
    f.text("msg_lbl", 104, 6, "one object-list message per frame", 7, DARK,
           "left", width=132)
    f.text("bn", 240, 6, "<i>b</i>(<i>n</i>) = <i>n</i> (<i>r</i> + 16) bytes", 8,
           DARK, "right", width=104)

    # camera nodes: four frames, dark -> light, last one dashed
    CY = 42.0
    for i in range(len(RAMP) - 1, -1, -1):
        col, lw, dash = RAMP[i]
        f.rect(f"cam{i}", 6 + 6.0 * i, CY - 4.5 * i, 66, 36,
               stroke=col, fill=WHITE, lw=lw, dash=dash)
    f.text("cam_t1", 6, CY + 4, "camera node", 8, DARK, "center", width=66, h=13,
           owner="cam0")
    f.text("cam_t2", 6, CY + 19, "detector", 7, DARK, "center", width=66, h=12,
           owner="cam0")
    f.text("cam_ell", 94, 28, "…", 8, DARK, "left", width=11)

    # one object-list message per frame: camera -> record stack
    f.line("a_msg", [(90, 60), (198, 60)], arrow=True, arrow_size=3.0)

    # the record strip: four tiles, dark -> light, then an ellipsis
    RX, RY = 202.0, 52.0
    for i in range(3, -1, -1):
        col, lw = RAMP[i][0], RAMP[i][1]
        f.rect(f"rec{i}", RX + 7.0 * i, RY - 4.0 * i, 56, 16,
               stroke=col, fill=WHITE, lw=lw)
    f.line("rec_div", [(RX + 28, RY), (RX + 28, RY + 16)], lw=0.5 / SCALE)
    f.text("rec_p", RX, RY, "<i>r</i> B", 7, DARK, "center", width=28, h=16,
           owner="rec0")
    f.text("rec_e", RX + 28, RY, "16 B", 7, DARK, "center", width=28, h=16,
           owner="rec0")
    f.text("rec_ell", 284, 38, "…", 8, DARK, "left", width=12)
    f.text("rec_n", 304, 40, "<i>n</i> records", 7, DARK, "left", width=38)

    # the field list of a record: two hanging-indent rows, all eight fields
    FLD_X, FLD_Y, FLD_H = 64.0, 79.5, 10.5
    f.text("fld_a", FLD_X, FLD_Y,
           "fields: identity · position · velocity · extent", 7, DARK, "left",
           h=FLD_H)
    f.text("fld_b", FLD_X + measure_html("fields: ", 7), FLD_Y + 11.0,
           "class · confidence · age · existence status", 7, DARK, "left",
           h=FLD_H)

    # message flow into the gateway: camera -> link stage
    f.line("a_in", [(26, 78), (26, 128)], arrow=True, arrow_size=3.2)

    # ------------------------------------------------------------- gateway
    f.rect("gw", 6, 104, 280, 228, stroke=GREY, fill=WHITE, lw=LW_GROUP)
    f.text("gw_t", 40, 108, "gateway", 8, DARK, "left", bold=True, width=42,
           h=14, owner="gw")
    f.text("gw_s", 88, 108, "single core · FIFO · store-and-forward", 7, DARK,
           "left", width=152, h=14, owner="gw")

    # ---- stage 1: link ---------------------------------------------------
    # two columns: the frame timeline on the left, the two budget lines right
    f.rect("link", 12, 128, 268, 65, stroke=DARK, fill=WHITE, lw=LW_STAGE)
    f.text("link_h", 20, 130, "link", 8, DARK, "left", bold=True, width=24,
           h=14, owner="link")
    f.rect("link_chip", 202, 130, 70, 17, stroke=DARK, fill=WHITE,
           lw=0.5 / SCALE, text="100BASE-T1", size=8, spacing=2)
    f.manifest[-1]["owner"] = "link"
    f.text("link_st", 132, 150, "service time = <i>b</i>(<i>n</i>)/"
           "<i>R</i><sub>link</sub>", 8, DARK, "left", width=110, h=16,
           owner="link")
    f.text("link_r", 132, 168, "<i>R</i><sub>link</sub> = 0.90 × line rate", 7,
           DARK, "left", width=88, h=16, owner="link")

    # frame timeline: one message per frame, the message repeats every 1/f.
    # three ticks, each carrying a two-card stack, then an ellipsis.
    YA = 152.5
    f.line("tl_axis", [(20, YA), (88, YA)], color=GREY, lw=0.5 / SCALE,
           arrow=True, arrow_size=2.6)
    for i, tx in enumerate((28.0, 46.0, 64.0)):
        f.line(f"tl_tick{i}", [(tx, YA - 2.2), (tx, YA + 2.2)], color=GREY,
               lw=0.5 / SCALE)
        f.rect(f"tl_stk{i}b", tx - 3.2, 144.9, 10.0, 5.2, stroke=GREY,
               lw=0.5 / SCALE)
        f.rect(f"tl_stk{i}a", tx - 5.0, 146.7, 10.0, 5.2, stroke=DARK,
               lw=0.5 / SCALE)
    f.text("tl_ell", 72.4, 143.4, "…", 7, DARK, "left", width=11, h=8,
           owner="link")
    f.text("tl_per", 20, 154, "frame period 1/<i>f</i>", 7, DARK, "left",
           width=64, h=11, owner="link")
    f.text("tl_cap1", 20, 165, "one message per frame,", 7, DARK, "left",
           width=95, h=12, owner="link")
    f.text("tl_cap2", 20, 177, "repeated at <i>f</i>", 7, DARK, "left",
           width=95, h=12, owner="link")

    # ---- FIFO between the two stages -------------------------------------
    f.line("a_fifo", [(146, 193), (146, 208)], arrow=True, arrow_size=3.0)
    f.text("fifo", 154, 195.5, "FIFO", 7, DARK, "left", width=26, h=12)

    # ---- stage 2: receiver -----------------------------------------------
    f.rect("rcv", 12, 208, 268, 80, stroke=DARK, fill=WHITE, lw=LW_STAGE)
    f.text("rcv_h", 20, 212, "receiver", 8, DARK, "left", bold=True, width=42,
           h=14, owner="rcv")
    f.text("rcv_s", 78, 212, "service time = <i>S</i>(<i>n</i>) (measured)", 8,
           DARK, "left", width=142, h=14, owner="rcv")
    f.text("rcv_c", 20, 253, "codec: JSON | fixed-layout binary", 7, DARK,
           "left", width=136, h=13, owner="rcv")
    f.text("rcv_a", 20, 267, "association: global greedy | 5 m spatial hash", 7,
           DARK, "left", width=176, h=13, owner="rcv")
    chip = [("dsr", 20, "deserialise"), ("asc", 104, "associate"),
            ("upd", 188, "update")]
    for cid, x0, txt in chip:
        f.rect("c_" + cid, x0, 231, 68, 17, stroke=DARK, fill=WHITE,
               lw=0.5 / SCALE, text=txt, size=7, spacing=2)
        f.manifest[-1]["owner"] = "rcv"
    f.line("a_dsr", [(88, 239.5), (104, 239.5)], arrow=True, arrow_size=2.8)
    f.line("a_asc", [(172, 239.5), (188, 239.5)], arrow=True, arrow_size=2.8)

    # ---- band 3: the two parallel budgets, then the criterion ------------
    f.rect("bud_link", 12, 294, 126, 17, stroke=BLUE, fill=WHITE,
           lw=0.75 / SCALE)
    f.text("bl_t", 12, 294, "<i>u</i><sub>link</sub> = <i>N</i><sub>cam</sub> "
           "<i>f</i> <i>b</i>(<i>n</i>)/<i>R</i><sub>link</sub>", 8, BLUE,
           "center", width=126, h=17, owner="bud_link")
    f.rect("bud_recv", 150, 294, 126, 17, stroke=VERM, fill=WHITE,
           lw=0.75 / SCALE)
    f.text("br_t", 150, 294, "<i>ρ</i><sub>recv</sub> = <i>N</i><sub>cam</sub> "
           "<i>f</i> <i>S</i>(<i>n</i>)/<i>C</i>", 8, VERM, "center", width=126,
           h=17, owner="bud_recv")
    f.text("crit", 12, 316, "capacity when max(<i>u</i><sub>link</sub>, "
           "<i>ρ</i><sub>recv</sub>) ≥ 1", 7, DARK, "center", width=268, h=13,
           owner="gw")

    # ------------------------------------------------------------- output
    f.rect("fused", 296, 222, 48, 36, stroke=DARK, fill=WHITE, lw=LW_STAGE)
    f.text("fu_t1", 296, 224, "fused", 8, DARK, "center", width=48, h=15,
           owner="fused")
    f.text("fu_t2", 296, 240, "scene", 8, DARK, "center", width=48, h=15,
           owner="fused")
    f.line("a_out", [(280, 242), (296, 242)], arrow=True, arrow_size=3.0)

    return f


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "fig0_system_model.drawio"
    fig = build()
    with open(out, "w", encoding="utf-8") as fh:
        fh.write(fig.to_xml())
    print("wrote", out, "cells:", len(fig.cells), "edges:", len(fig.edges),
          "text cells:", len(fig.manifest))
