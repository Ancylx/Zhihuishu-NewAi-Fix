#!/usr/bin/env python3
"""Build a patched Autovisor.exe.

Replaces a small set of functions inside the frozen PyInstaller bundle
(modules.ai_smart / modules.tasks) with the implementations in
``replacements.py``, then rebuilds the PYZ archive and the embedded
CArchive in place. Every other PYZ entry is copied byte-for-byte.

Usage:
    python patch_exe.py --exe Autovisor.exe --out Autovisor.fixed.exe
"""

import argparse
import marshal
import os
import struct
import types
import zlib

COOKIE_MAGIC = b"MEI\014\013\012\013\016"
COOKIE_FORMAT = "!8sIIII64s"
COOKIE_LEN = struct.calcsize(COOKIE_FORMAT)
TOC_FORMAT = "!IIIIBc"
TOC_LEN = struct.calcsize(TOC_FORMAT)

# module -> function names that replacements.py provides
PATCH_TARGETS = {
    "modules.ai_smart": (
        "_load_home",
        "_find_target_item",
        "activate_resource",
        "_wait_until_completed",
    ),
    "modules.tasks": (
        "is_expected_polling_error",
        "wait_until_verification_hidden",
    ),
}


def parse_archive(data):
    """Split an exe into (bootloader, entries, pyvers, pylib)."""
    cstart = data.rfind(COOKIE_MAGIC)
    if cstart < 0:
        raise SystemExit("cookie magic not found: not a PyInstaller executable?")
    _, archive_length, toc_offset, toc_length, pyvers, pylib = struct.unpack(
        COOKIE_FORMAT, data[cstart:cstart + COOKIE_LEN]
    )
    arch_start = cstart + COOKIE_LEN - archive_length
    toc_data = data[arch_start + toc_offset: arch_start + toc_offset + toc_length]

    entries = []
    pos = 0
    while pos < len(toc_data):
        entry_length, off, length, unclen, comp, tc = struct.unpack_from(TOC_FORMAT, toc_data, pos)
        name_len = entry_length - TOC_LEN
        raw_name = toc_data[pos + TOC_LEN: pos + TOC_LEN + name_len].split(b"\x00", 1)[0]
        entries.append({
            "name": raw_name.decode("utf-8"),
            "typecode": tc,
            "compress": comp,
            "unclen": unclen,
            "blob": data[arch_start + off: arch_start + off + length] if length else b"",
        })
        pos += entry_length
    return data[:arch_start], entries, pyvers, pylib


def load_replacement_code(path):
    ns = {}
    with open(path, encoding="utf-8") as fp:
        exec(fp.read(), ns)  # noqa: S102 - local trusted file
    return ns["REPLACEMENTS"]


def compile_replacements(source):
    module = compile(source, "<replacements>", "exec")
    return {c.co_name: c for c in module.co_consts if isinstance(c, types.CodeType)}


def patch_pyz(pyz, module_name, new_funcs, verbose=True):
    if pyz[:4] != b"PYZ\0":
        raise SystemExit("unexpected PYZ header")
    toc_offset = struct.unpack("!i", pyz[8:12])[0]
    toc = dict(marshal.loads(pyz[toc_offset:]))
    header = bytearray(pyz[:17])

    blobs = sorted(toc.items(), key=lambda kv: kv[1][1])
    out_blobs, new_toc, q = [], [], 17
    patched = False
    for name, (tc, off, length) in blobs:
        raw = pyz[off:off + length]
        if name == module_name:
            code = marshal.loads(zlib.decompress(raw))
            consts, hit = [], []
            for c in code.co_consts:
                if isinstance(c, types.CodeType) and c.co_name in new_funcs:
                    consts.append(new_funcs[c.co_name])
                    hit.append(c.co_name)
                else:
                    consts.append(c)
            missing = set(new_funcs) - set(hit)
            if missing:
                raise SystemExit(f"{module_name}: functions not found: {sorted(missing)}")
            code = code.replace(co_consts=tuple(consts))
            raw = zlib.compress(marshal.dumps(code), 6)
            patched = True
            if verbose:
                print(f"  patched {module_name}: {hit}")
        new_toc.append((name, (tc, q, len(raw))))
        out_blobs.append(raw)
        q += len(raw)

    if not patched:
        raise SystemExit(f"{module_name} not present in archive")
    toc_bytes = marshal.dumps(new_toc)
    header[8:12] = struct.pack("!i", q)
    if verbose:
        print(f"  PYZ {len(pyz)} -> {q + len(toc_bytes)} bytes")
    return bytes(header) + b"".join(out_blobs) + toc_bytes


def build_archive(bootloader, entries, pyz_new, pyvers, pylib):
    out = bytearray()
    toc_entries = []
    used = False
    for e in entries:
        if e["name"] == "PYZ.pyz":
            blob, comp, unclen = pyz_new, 0, len(pyz_new)
            used = True
        else:
            blob, comp, unclen = e["blob"], e["compress"], e["unclen"]
        off = len(out)
        out += blob

        nb = e["name"].encode("utf-8")
        name_len = len(nb) + 1
        elen = TOC_LEN + name_len
        if elen % 16 != 0:
            name_len += 16 - (elen % 16)
        tc_b = e["typecode"].encode("ascii") if isinstance(e["typecode"], str) else e["typecode"]
        toc_entries.append(struct.pack(
            TOC_FORMAT + f"{name_len}s", TOC_LEN + name_len,
            off, len(blob), unclen, comp, tc_b, nb,
        ))

    if not used:
        raise SystemExit("PYZ.pyz entry not found")
    toc_new = b"".join(toc_entries)
    toc_offset = len(out)
    out += toc_new
    archive_length = len(out) + COOKIE_LEN
    out += struct.pack(COOKIE_FORMAT, COOKIE_MAGIC, archive_length, toc_offset,
                       len(toc_new), pyvers, pylib)
    return bootloader + bytes(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--exe", required=True, help="original Autovisor.exe")
    ap.add_argument("--out", required=True, help="output path for the patched exe")
    ap.add_argument("--replacements", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "replacements.py"))
    args = ap.parse_args()

    funcs = compile_replacements(load_replacement_code(args.replacements))
    print("replacement functions:", sorted(funcs))

    with open(args.exe, "rb") as fp:
        data = fp.read()
    bootloader, entries, pyvers, pylib = parse_archive(data)
    print(f"entries: {len(entries)} | pyvers: {pyvers}")

    pyz = next(e for e in entries if e["name"] == "PYZ.pyz")["blob"]
    for module, names in PATCH_TARGETS.items():
        missing = [n for n in names if n not in funcs]
        if missing:
            raise SystemExit(f"replacements.py is missing: {missing}")
        pyz = patch_pyz(pyz, module, {n: funcs[n] for n in names})

    final = build_archive(bootloader, entries, pyz, pyvers, pylib)
    tmp = args.out + ".tmp"
    with open(tmp, "wb") as fp:
        fp.write(final)
    os.replace(tmp, args.out)
    print(f"wrote {args.out} ({len(final)} bytes)")


if __name__ == "__main__":
    main()
