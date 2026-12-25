#!/usr/bin/env python3
"""Generate 4K-friendly KOTOR 1 UI overrides from your own local game files:

1. Extracts all fnt_*.tpc fonts from TexturePacks/swpc_tex_gui.erf, upscales textures 2x
   with ffmpeg (Lanczos) to uncompressed 32-bit .tga, and scales fontheight, baselineheight,
   and texturewidth equally (default 2.0x) so glyphs stay proportional.
2. Extracts dialog.gui from chitin.key + data/gui.bif and expands LB_REPLIES / LBL_MESSAGE /
   SCROLLBAR / PROTOITEM heights so 4K dialogue replies fit inside the bottom letterbox.
3. Scales the top-left minimap controls (LBL_MAPBORDER, LBL_MAPVIEW, LBL_ARROW) in any
   Override/mipc*.gui files (default 4x).
"""
import argparse
import glob
import os
import re
import shutil
import struct
import subprocess
import sys


def decode_dxt5(data: bytes, w: int, h: int) -> bytes:
    out = bytearray(w * h * 4)
    bw, bh = w // 4, h // 4
    pos = 0
    for by in range(bh):
        for bx in range(bw):
            a0, a1 = data[pos], data[pos + 1]
            abits = int.from_bytes(data[pos + 2 : pos + 8], "little")
            alphas = [a0, a1, 0, 0, 0, 0, 0, 0]
            if a0 > a1:
                for k in range(1, 7):
                    alphas[k + 1] = ((7 - k) * a0 + k * a1 + 3) // 7
            else:
                for k in range(1, 5):
                    alphas[k + 1] = ((5 - k) * a0 + k * a1 + 2) // 5
                alphas[6], alphas[7] = 0, 255
            c0, c1, cbits = struct.unpack_from("<HHI", data, pos + 8)
            pos += 16
            r0, g0, b0 = ((c0 >> 11) & 31) * 255 // 31, ((c0 >> 5) & 63) * 255 // 63, (c0 & 31) * 255 // 31
            r1, g1, b1 = ((c1 >> 11) & 31) * 255 // 31, ((c1 >> 5) & 63) * 255 // 63, (c1 & 31) * 255 // 31
            cols = [
                (r0, g0, b0),
                (r1, g1, b1),
                ((2 * r0 + r1 + 1) // 3, (2 * g0 + g1 + 1) // 3, (2 * b0 + b1 + 1) // 3),
                ((r0 + 2 * r1 + 1) // 3, (g0 + 2 * g1 + 1) // 3, (b0 + 2 * b1 + 1) // 3),
            ]
            for py in range(4):
                row_off = ((by * 4 + py) * w + bx * 4) * 4
                for px in range(4):
                    idx = py * 4 + px
                    a = alphas[(abits >> (3 * idx)) & 7]
                    r, g, b = cols[(cbits >> (2 * idx)) & 3]
                    o = row_off + px * 4
                    out[o], out[o + 1], out[o + 2], out[o + 3] = r, g, b, a
    return bytes(out)


def upscale_to_tga(rgba: bytes, w: int, h: int, out_tga: str, ffmpeg: str) -> None:
    nw, nh = w * 2, h * 2
    p = subprocess.run(
        [
            ffmpeg, "-loglevel", "error",
            "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{w}x{h}", "-i", "-",
            "-vf", f"scale={nw}:{nh}:flags=lanczos",
            "-f", "rawvideo", "-pix_fmt", "bgra", "-",
        ],
        input=rgba, capture_output=True, check=True,
    )
    bgra = p.stdout
    assert len(bgra) == nw * nh * 4
    hdr = struct.pack("<BBBHHBHHHHBB", 0, 0, 2, 0, 0, 0, 0, 0, nw, nh, 32, 0x08)
    with open(out_tga, "wb") as f:
        f.write(hdr)
        f.write(bgra)


def parse_gff_root(raw: bytearray) -> dict:
    s_off, s_cnt, f_off, f_cnt, l_off, l_cnt, fd_off, fd_cnt, fi_off, fi_cnt, li_off, li_cnt = struct.unpack_from("<12I", raw, 8)

    def get_label(idx: int) -> str:
        return raw[l_off + idx * 16 : l_off + (idx + 1) * 16].split(b"\0")[0].decode("latin1")

    def read_struct(sidx: int) -> dict:
        _, d_or_o, fcount = struct.unpack_from("<3I", raw, s_off + sidx * 12)
        if fcount == 0:
            return {}
        fidxs = [d_or_o] if fcount == 1 else struct.unpack_from(f"<{fcount}I", raw, fi_off + d_or_o)
        out = {}
        for fi in fidxs:
            ft, li, dvo = struct.unpack_from("<3I", raw, f_off + fi * 12)
            lbl = get_label(li)
            if ft in (0, 1, 2, 3, 4, 5):
                val = struct.unpack("<i", struct.pack("<I", dvo))[0] if ft in (1, 3, 5) else dvo
                out[lbl] = (ft, val, f_off + fi * 12 + 8)
            elif ft == 10:
                slen = struct.unpack_from("<I", raw, fd_off + dvo)[0]
                out[lbl] = (ft, raw[fd_off + dvo + 4 : fd_off + dvo + 4 + slen].decode("latin1"), None)
            elif ft == 14:
                out[lbl] = (ft, read_struct(dvo), dvo)
            elif ft == 15:
                lcnt = struct.unpack_from("<I", raw, li_off + dvo)[0]
                sidxs = struct.unpack_from(f"<{lcnt}I", raw, li_off + dvo + 4)
                out[lbl] = (ft, [read_struct(si) for si in sidxs], dvo)
        return out

    return read_struct(0)


def upscale_fonts(gamedir: str, ovr: str, scale: float, ffmpeg: str) -> None:
    erf = os.path.join(gamedir, "TexturePacks", "swpc_tex_gui.erf")
    if not os.path.isfile(erf):
        sys.exit(f"ERROR: {erf} not found")
    b = open(erf, "rb").read()
    _, _, entry_cnt, _, off_key, off_res = struct.unpack_from("<6I", b, 8)
    count = 0
    for i in range(entry_cnt):
        k = off_key + i * 24
        resref = b[k : k + 16].split(b"\0")[0].decode("latin1")
        resid, _ = struct.unpack_from("<IH", b, k + 16)
        if not resref.lower().startswith("fnt_"):
            continue
        ro, rsz = struct.unpack_from("<II", b, off_res + resid * 8)
        tpc = b[ro : ro + rsz]
        data_sz, _, w, h, enc, _ = struct.unpack_from("<IfHHBB", tpc, 0)
        if data_sz == 0 and enc == 4:
            img_sz, rgba = w * h * 4, tpc[128 : 128 + w * h * 4]
        elif data_sz > 0 and enc == 4:
            img_sz, rgba = data_sz, decode_dxt5(tpc[128 : 128 + data_sz], w, h)
        else:
            continue
        upscale_to_tga(rgba, w, h, os.path.join(ovr, f"{resref}.tga"), ffmpeg)
        txi_raw = tpc[128 + img_sz :].decode("latin1").rstrip("\x00")
        lines = []
        for line in txi_raw.splitlines():
            m = re.match(r"^(\s*)(fontheight|baselineheight|texturewidth|fontwidth)(\s+)([0-9.]+)(.*)$", line, re.I)
            if m:
                line = f"{m.group(1)}{m.group(2)}{m.group(3)}{float(m.group(4)) * scale:.6f}{m.group(5)}"
            lines.append(line)
        open(os.path.join(ovr, f"{resref}.txi"), "wb").write(("\r\n".join(lines) + "\r\n").encode("latin1"))
        count += 1
    print(f"Fonts: generated {count} upscaled 2x .tga + {scale:.1f}x proportional .txi pairs in {ovr}")


def expand_dialog_gui(gamedir: str, ovr: str) -> None:
    key_path = os.path.join(gamedir, "chitin.key")
    if not os.path.isfile(key_path):
        print("Skipping dialog.gui: chitin.key not found")
        return
    key = open(key_path, "rb").read()
    bif_cnt, key_cnt, off_ftab, off_ktab = struct.unpack_from("<4I", key, 8)
    bifs = []
    for i in range(bif_cnt):
        _, fnoff, fnlen, _ = struct.unpack_from("<IIHH", key, off_ftab + i * 12)
        bifs.append(key[fnoff : fnoff + fnlen].rstrip(b"\0").decode("latin1").replace("\\", "/"))
    for i in range(key_cnt):
        o = off_ktab + i * 22
        resref = key[o : o + 16].split(b"\0")[0].decode("latin1")
        rtype, resid = struct.unpack_from("<HI", key, o + 16)
        if resref.lower() == "dialog" and rtype == 2047:
            bif_p = os.path.join(gamedir, bifs[resid >> 20])
            if not os.path.exists(bif_p):
                d, f = os.path.split(bif_p)
                for cand in os.listdir(d):
                    if cand.lower() == f.lower():
                        bif_p = os.path.join(d, cand)
                        break
            bb = open(bif_p, "rb").read()
            _, _, off_v = struct.unpack_from("<3I", bb, 8)
            _, roff, rsz, _ = struct.unpack_from("<4I", bb, off_v + (resid & 0xFFFFF) * 16)
            raw = bytearray(bb[roff : roff + rsz])
            bak = os.path.join(ovr, "dialog.gui.bak")
            if not os.path.exists(bak):
                open(bak, "wb").write(raw)
            root = parse_gff_root(raw)
            struct.pack_into("<i", raw, root["EXTENT"][1]["HEIGHT"][2], 320)
            for ctrl in root["CONTROLS"][1]:
                tag = ctrl["TAG"][1]
                if tag == "LBL_MESSAGE":
                    struct.pack_into("<i", raw, ctrl["EXTENT"][1]["HEIGHT"][2], 320)
                elif tag == "LB_REPLIES":
                    struct.pack_into("<i", raw, ctrl["EXTENT"][1]["HEIGHT"][2], 316)
                    struct.pack_into("<i", raw, ctrl["SCROLLBAR"][1]["EXTENT"][1]["HEIGHT"][2], 316)
                    struct.pack_into("<i", raw, ctrl["PROTOITEM"][1]["EXTENT"][1]["HEIGHT"][2], 38)
            open(os.path.join(ovr, "dialog.gui"), "wb").write(raw)
            print("Dialog: wrote expanded Override/dialog.gui (LB_REPLIES=316px, PROTOITEM=38px)")
            return


def scale_minimap(ovr: str, scale: int) -> None:
    targets = {"LBL_MAPBORDER", "LBL_MAPVIEW", "LBL_ARROW"}
    files = sorted(glob.glob(os.path.join(ovr, "mipc*.gui")))
    if not files:
        print("Minimap: no Override/mipc*.gui files found (install KotOR High Resolution Menus first if desired)")
        return
    for p in files:
        bak = p + ".bak"
        if not os.path.exists(bak):
            shutil.copy2(p, bak)
        raw = bytearray(open(bak, "rb").read())
        root = parse_gff_root(raw)
        for ctrl in root.get("CONTROLS", (None, []))[1]:
            if ctrl.get("TAG", (None, ""))[1] not in targets:
                continue
            ext = ctrl["EXTENT"][1]
            for k in ("LEFT", "TOP", "WIDTH", "HEIGHT"):
                struct.pack_into("<i", raw, ext[k][2], ext[k][1] * scale)
        open(p, "wb").write(raw)
    print(f"Minimap: scaled {len(files)} Override/mipc*.gui files by {scale}x")


def main() -> int:
    ap = argparse.ArgumentParser(description="Generate 4K KOTOR 1 fonts, dialog box, and minimap overrides")
    ap.add_argument("gamedir", help="Path to KOTOR game data directory (containing swkotor.exe)")
    ap.add_argument("--font-scale", type=float, default=2.0, help="Proportional font scale (default: 2.0)")
    ap.add_argument("--minimap-scale", type=int, default=4, help="Minimap integer scale (default: 4)")
    ap.add_argument("--ffmpeg", default=shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg", help="Path to ffmpeg")
    args = ap.parse_args()

    if not os.path.isfile(args.ffmpeg):
        sys.exit("ERROR: ffmpeg not found (install via `brew install ffmpeg`)")
    ovr = os.path.join(os.path.abspath(args.gamedir), "Override")
    os.makedirs(ovr, exist_ok=True)
    upscale_fonts(os.path.abspath(args.gamedir), ovr, args.font_scale, args.ffmpeg)
    expand_dialog_gui(os.path.abspath(args.gamedir), ovr)
    scale_minimap(ovr, args.minimap_scale)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
