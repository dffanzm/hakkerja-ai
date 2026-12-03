"""Render flow/arsitektur_flow_hakkerja.drawio menjadi gambar PNG resolusi tinggi di folder flow/."""

from __future__ import annotations

import html
import textwrap
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Dict, List, Tuple

from PIL import Image, ImageDraw, ImageFont

BASE_DIR = Path(__file__).resolve().parent.parent
DRAWIO_PATH = BASE_DIR / "flow" / "arsitektur_flow_hakkerja.drawio"

FONT_REG = "C:/Windows/Fonts/segoeui.ttf"
FONT_BOLD = "C:/Windows/Fonts/segoeuib.ttf"
FONT_ITAL = "C:/Windows/Fonts/segoeuii.ttf"


def _get_font(size: int, bold: bool = False, italic: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    path = FONT_BOLD if bold else (FONT_ITAL if italic else FONT_REG)
    try:
        return ImageFont.truetype(path, size)
    except Exception:
        return ImageFont.load_default()


def _parse_style(style_str: str) -> Dict[str, str | bool]:
    out: Dict[str, str | bool] = {}
    for part in (style_str or "").split(";"):
        if "=" in part:
            k, v = part.split("=", 1)
            out[k] = v
        elif part:
            out[part] = True
    return out


def _render_diagram(diagram_el: ET.Element, out_path: Path) -> None:
    model = diagram_el.find("mxGraphModel")
    if model is None:
        return

    w_page = int(float(model.attrib.get("pageWidth", "1600")))
    h_page = int(float(model.attrib.get("pageHeight", "1000")))
    scale = 1.5

    img = Image.new("RGB", (int(w_page * scale), int(h_page * scale)), "#FFFFFF")
    draw = ImageDraw.Draw(img)

    root = model.find("root")
    if root is None:
        return

    cells = {c.attrib["id"]: c for c in root.findall("mxCell") if "id" in c.attrib}
    abs_pos: Dict[str, Tuple[float, float, float, float]] = {}

    def get_abs(cid: str) -> Tuple[float, float, float, float]:
        if cid in abs_pos:
            return abs_pos[cid]
        cell = cells.get(cid)
        if cell is None:
            return (0.0, 0.0, 0.0, 0.0)
        geom = cell.find("mxGeometry")
        x = float(geom.attrib.get("x", "0")) if geom is not None else 0.0
        y = float(geom.attrib.get("y", "0")) if geom is not None else 0.0
        w = float(geom.attrib.get("width", "0")) if geom is not None else 0.0
        h = float(geom.attrib.get("height", "0")) if geom is not None else 0.0
        pid = cell.attrib.get("parent")
        if pid and pid in cells and pid not in ("0", "1"):
            px, py, _, _ = get_abs(pid)
            x += px
            y += py
        abs_pos[cid] = (x, y, w, h)
        return abs_pos[cid]

    # Separate swimlanes (containers), leaf boxes, and edges for clean z-order
    swimlanes: List[ET.Element] = []
    leaf_boxes: List[ET.Element] = []
    edges: List[ET.Element] = []
    for cell in root.findall("mxCell"):
        cid = cell.attrib.get("id", "")
        if cid in ("0", "1"):
            continue
        if cell.attrib.get("vertex") == "1":
            get_abs(cid)
            st = _parse_style(cell.attrib.get("style", ""))
            if "swimlane" in st:
                swimlanes.append(cell)
            else:
                leaf_boxes.append(cell)
        elif cell.attrib.get("edge") == "1":
            edges.append(cell)

    def draw_vertex(cell: ET.Element) -> None:
        cid = cell.attrib["id"]
        x, y, w, h = [v * scale for v in get_abs(cid)]
        st = _parse_style(cell.attrib.get("style", ""))
        fill = str(st.get("fillColor", "none"))
        stroke = str(st.get("strokeColor", "none"))
        fcolor = str(st.get("fontColor", "#0F172A"))
        fsize = int(float(str(st.get("fontSize", "12"))) * scale)
        bold = st.get("fontStyle") == "1"
        italic = st.get("fontStyle") == "2"
        is_swim = "swimlane" in st
        start_size = int(float(str(st.get("startSize", "28"))) * scale)
        val = html.unescape(cell.attrib.get("value") or "")

        outline_color = None if stroke == "none" else stroke
        stroke_w = max(1, int(1.5 * scale))

        if fill != "none":
            if is_swim or "rounded" in st:
                draw.rounded_rectangle(
                    [x, y, x + w, y + h],
                    radius=int(10 * scale),
                    fill=fill,
                    outline=outline_color,
                    width=stroke_w,
                )
            else:
                draw.rectangle([x, y, x + w, y + h], fill=fill, outline=outline_color, width=stroke_w)
        elif outline_color is not None:
            draw.rounded_rectangle([x, y, x + w, y + h], radius=int(8 * scale), outline=outline_color, width=stroke_w)

        if is_swim and outline_color is not None:
            draw.line([x, y + start_size, x + w, y + start_size], fill=outline_color, width=stroke_w)

        font = _get_font(fsize, bold=bold, italic=italic)
        lines: List[str] = []
        max_chars = max(14, int((w - 18 * scale) / (fsize * 0.50)))
        for raw_line in val.split("\n"):
            if not raw_line.strip():
                lines.append("")
            else:
                lines.extend(textwrap.wrap(raw_line, width=max_chars) or [""])

        line_h = int(fsize * 1.32)
        if is_swim:
            ty = y + max(2.0, (start_size - line_h) / 2.0)
            draw.text((x + 12 * scale, ty), lines[0] if lines else "", fill=fcolor, font=font)
        else:
            total_th = len(lines) * line_h
            ty = y + max(6 * scale, (h - total_th) / 2.0)
            align_left = st.get("align") == "left"
            for line in lines:
                bbox = draw.textbbox((0, 0), line, font=font)
                tw = bbox[2] - bbox[0]
                tx = (x + 12 * scale) if align_left else (x + (w - tw) / 2.0)
                draw.text((tx, ty), line, fill=fcolor, font=font)
                ty += line_h

    def draw_edge(edge: ET.Element) -> None:
        src = edge.attrib.get("source", "")
        tgt = edge.attrib.get("target", "")
        if src not in abs_pos or tgt not in abs_pos:
            return
        sx, sy, sw, sh = [v * scale for v in abs_pos[src]]
        tx, ty, tw, th = [v * scale for v in abs_pos[tgt]]
        st = _parse_style(edge.attrib.get("style", ""))
        scolor = str(st.get("strokeColor", "#475569"))
        swidth = max(1, int(float(str(st.get("strokeWidth", "2"))) * scale))

        scx, scy = sx + sw / 2.0, sy + sh / 2.0
        tcx, tcy = tx + tw / 2.0, ty + th / 2.0

        if tx >= sx + sw - 5:
            p1 = (sx + sw, scy)
            p2 = (tx, tcy)
            mid_x = (p1[0] + p2[0]) / 2.0
            pts = [p1, (mid_x, p1[1]), (mid_x, p2[1]), p2]
        elif ty >= sy + sh - 5:
            p1 = (scx, sy + sh)
            p2 = (tcx, ty)
            mid_y = (p1[1] + p2[1]) / 2.0
            pts = [p1, (p1[0], mid_y), (p2[0], mid_y), p2]
        elif sy >= ty + th - 5:
            p1 = (scx, sy)
            p2 = (tcx, ty + th)
            mid_y = (p1[1] + p2[1]) / 2.0
            pts = [p1, (p1[0], mid_y), (p2[0], mid_y), p2]
        else:
            p1 = (sx + sw, scy)
            p2 = (tx, tcy)
            pts = [p1, p2]

        draw.line(pts, fill=scolor, width=swidth)

        ex, ey = pts[-1]
        px, py = pts[-2]
        ah = 7 * scale
        if abs(ex - px) >= abs(ey - py):
            dir_x = 1 if ex >= px else -1
            draw.polygon([(ex, ey), (ex - dir_x * ah, ey - ah * 0.55), (ex - dir_x * ah, ey + ah * 0.55)], fill=scolor)
        else:
            dir_y = 1 if ey >= py else -1
            draw.polygon([(ex, ey), (ex - ah * 0.55, ey - dir_y * ah), (ex + ah * 0.55, ey - dir_y * ah)], fill=scolor)

        lbl = html.unescape((edge.attrib.get("value") or "").strip())
        if lbl:
            mx = (pts[0][0] + pts[-1][0]) / 2.0
            my = (pts[0][1] + pts[-1][1]) / 2.0 - 10 * scale
            lfont = _get_font(int(10 * scale), bold=True)
            bbox = draw.textbbox((0, 0), lbl, font=lfont)
            lw, lh = bbox[2] - bbox[0], bbox[3] - bbox[1]
            draw.rectangle([mx - lw / 2.0 - 4, my - 2, mx + lw / 2.0 + 4, my + lh + 2], fill="#FFFFFF")
            draw.text((mx - lw / 2.0, my), lbl, fill=scolor, font=lfont)

    # Render in clean z-order: swimlanes -> edges -> leaf boxes -> edge labels
    for s_cell in swimlanes:
        draw_vertex(s_cell)
    for e_cell in edges:
        draw_edge(e_cell)
    for l_cell in leaf_boxes:
        draw_vertex(l_cell)

    img.save(str(out_path))
    print(f"Saved {out_path.name}: {img.size}")


def main() -> None:
    tree = ET.parse(str(DRAWIO_PATH))
    diagrams = tree.getroot().findall("diagram")
    outputs = [
        BASE_DIR / "flow" / "1_arsitektur_4_mesin.png",
        BASE_DIR / "flow" / "2_pipeline_crisp_dm.png",
    ]
    for diag, out in zip(diagrams, outputs):
        _render_diagram(diag, out)


if __name__ == "__main__":
    main()
