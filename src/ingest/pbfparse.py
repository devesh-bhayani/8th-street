#!/usr/bin/env python
"""
pbfparse — a pure-Python reader for OpenStreetMap PBF files (stdlib only).

WHAT THIS IS
------------
A minimal, dependency-free implementation of the OSM "PBF" (protocol-buffer)
file format, written for this project after every live OSM API (Overpass, the
OSM /map endpoint, NYC Open Data) was degraded/down on 2026-10-18. It parses
the static Geofabrik state extract (new-york-261018.osm.pbf, 498 MB) and hands
back OSM objects as plain Python data.

THE FORMAT (verified empirically 2026-10-19 against the Geofabrik 2026 file,
writingprogram "osmium/1.16.0")
-------------------------------
Canonical schema: the `openstreetmap/OSM-binary` GitHub repo
(`osmpbf/fileformat.proto` + `osmformat.proto` — NOT the 404-ing
`openstreetmap/osmpbf`). The file is a sequence of framed blobs:

    [4-byte BIG-ENDIAN length of BlobHeader][BlobHeader][Blob]
    BlobHeader  { string type = 1; bytes indexdata = 2; int32 datasize = 3; }
    Blob        { int32 raw_size = 2;  // UNcompressed size
                  oneof: bytes raw = 1 | bytes zlib_data = 3
                         | bytes lzma_data = 4 | bytes lz4_data = 6
                         | bytes zstd_data = 7; }

    First blob = HeaderBlock, all remaining blobs = PrimitiveBlocks
    (type tag "OSMHeader" / "OSMData").

Verified facts about the 2026 Geofabrik files (the ones this project uses):
  * The traditional 8-byte "PBF\\x01" magic prefix is OMITTED — the first byte
    is directly the 4-byte big-endian header length. (This reader accepts
    both: magic present or absent.)
  * Blob frame lengths are BIG-ENDIAN ("network byte order" per the proto
    comment). Reading them little-endian yields nonsense (e.g. 234 MB).
  * Current files compress with **zlib** (field 3); small payloads come out as
    zlib *stored* blocks (no compression), so the stdlib `zlib` module is
    enough — no `zstandard`/`lz4` packages needed.
  * The 498 MB NY-state file = 8036 blocks, all frame-valid, ending exactly at
    EOF. 56,885,738 nodes (7112 node blocks of 8000) + ~7.4M ways/relations.

Message layout (field numbers per osmformat.proto):

    HeaderBlock { bbox=1 (sint64 nanodegrees x4), required_features=4,
                  optional_features=5, writingprogram=16, source=17, ... }
    PrimitiveBlock { stringtable=1, repeated primitivegroup=2,
                     granularity=17 (default 100), date_granularity=18,
                     lat_offset=19, lon_offset=20 }
    PrimitiveGroup { repeated Node nodes=1; DenseNodes dense=2;
                     repeated Way ways=3; repeated Relation relations=4;
                     repeated ChangeSet changesets=5; }
    StringTable  { repeated bytes s = 1; }            // index 0 = "" always
    Node         { sint64 id=1; uint32 keys=2 packed; uint32 vals=3 packed;
                   Info info=4; sint64 lat=8; sint64 lon=9; }
    DenseNodes   { sint64 id=1 packed; DenseInfo denseinfo=5;
                   sint64 lat=8 packed; sint64 lon=9 packed;
                   int32 keys_vals=10 packed; }      // 0 = node delimiter
    Way          { int64 id=1; uint32 keys=2 packed; uint32 vals=3 packed;
                   Info info=4; sint64 refs=8 packed;   // DELTA-coded
                   sint64 lat=9, lon=10 packed }       // optional
    Relation     { int64 id=1; keys=2/vals=3 packed; Info info=4;
                   int32 roles_sid=8 packed; sint64 memids=9 packed (DELTA);
                   MemberType types=10 packed; }      // 0=NODE 1=WAY 2=RELATION

ENCODING GOTCHAS (why this file exists):
  * Packed repeated fields of id/lat/lon/memids/refs are DELTA-coded and
    zigzag-varint encoded (first value absolute, each subsequent = delta).
  * `DenseNodes.keys_vals` in current osmium (1.16) is written as PLAIN
    varints — NOT delta/zigzag (verified: plain decode yields exactly one
    "0" delimiter per node plus valid string-table index pairs; the classic
    delta/zigzag decode yields no delimiters at all). Older osmium files
    delta/zigzag it — set `dense_kv_plain=False` for those.
  * `Way.refs` is packed delta/zigzag like the others; node ids in 2026
    extracts reach ~14.3e9 (they are global OSM ids, not per-file counters —
    never sanity-check them against pre-2025 priors).
  * Coordinates are integers scaled by `granularity` (default 100):
        degrees = value * granularity / 1e9
    (the 1e9 base means granularity 100 → 1e-7 deg ≈ 1 cm resolution).
    lat_offset/lon_offset (PrimitiveBlock fields 19/20) are added to DENSE
    node coordinates; in the 2026 files they are 0.
  * Relation roles_sid/types are packed PLAIN (string-table index / enum).
    If either is shorter than memids, the missing entries default to 0
    (empty role / NODE type) per the proto — we pad them here.

PERFORMANCE
-----------
Pure Python, no C extensions. The hot loop is varint decoding: the full
NY-state file (56.9M nodes + 7.4M ways/relations, 8036 blocks) parses in a
few minutes; frame-walking alone runs ~1000 blocks/sec. Run heavy builds in
the background (`nohup ... &`) and log progress.

Usage:
    from pbfparse import PbfReader

    with PbfReader("data/raw/osm/ny-261018.osm.pbf") as r:
        print(r.header)                      # writingprogram, features, bbox ...
        r.walk(on_node=lambda i, lat, lon, tags: ...,   # any may be None
               on_way=lambda wid, refs, tags: ...,
               on_relation=lambda rid, memids, roles, types, tags: ...)
    # convenience per-class generators (each is a full pass over the file):
    for node_id, lat, lon, tags in r.nodes(): ...
    for way_id, refs, tags in r.ways(): ...
    for rel_id, memids, roles, types, tags in r.relations(): ...
    r.reset()   # rewind to the first data block (needed before a 2nd pass)

NOTE on traversal: `walk()` / the generators resume from `self._off` and
record their end position. A fresh `PbfReader` starts after the header
block; call `reset()` to re-run a full pass.
"""
from __future__ import annotations

import struct
import zlib
from typing import Callable, Iterator

__all__ = ["PbfReader", "MemberType"]

MemberType = {"NODE": 0, "WAY": 1, "RELATION": 2}


# ---------------------------------------------------------------------------
# wire-format primitives (protobuf, hand-rolled)
# ---------------------------------------------------------------------------

def _read_varint(buf: bytes, i: int, n: int) -> tuple[int, int]:
    """Decode one unsigned LEB128 varint from buf[i:]. Returns (value, new_i).

    PITFALL (cost a previous session hours): callers of this inside a
    *generator* MUST do `i += ln` after yielding a length-delimited field,
    or the walker silently re-reads / overflows.
    """
    v = 0
    s = 0
    while True:
        if i >= n:
            raise EOFError("varint runs past buffer end")
        x = buf[i]
        i += 1
        v |= (x & 0x7F) << s
        if not (x & 0x80):
            return v, i
        s += 7


def _zigzag(v: int) -> int:
    return (v >> 1) ^ -(v & 1)


def _parse_fields(buf: bytes) -> Iterator[tuple[int, int, int, bytes | None]]:
    """Yield (field_no, wire_type, varint_value, payload_bytes) for a message.

    wire_type 0 = varint           → value set, payload None
    wire_type 2 = length-delimited → payload set, value None
    wire_type 1/5 = fixed32/64    → payload = raw 4/8 bytes
    wire_type 3/4 = group start/end: the whole (nested) group is consumed and
    yielded once with payload = the group's raw bytes. (Groups are deprecated
    in proto3 but legal in proto2; OSM PBF uses none, we stay forward-compatible.)
    """
    i = 0
    n = len(buf)
    while i < n:
        tag, i = _read_varint(buf, i, n)
        fn, wt = tag >> 3, tag & 7
        if wt == 0:
            v, i = _read_varint(buf, i, n)
            yield fn, wt, v, None
        elif wt == 2:
            ln, i = _read_varint(buf, i, n)
            yield fn, wt, None, buf[i:i + ln]
            i += ln
        elif wt == 1:
            yield fn, wt, None, buf[i:i + 4]
            i += 4
        elif wt == 5:
            yield fn, wt, None, buf[i:i + 8]
            i += 8
        elif wt == 3:  # START_GROUP — find the matching END_GROUP
            start = i
            depth = 1
            while depth:
                t2, i = _read_varint(buf, i, n)
                w2 = t2 & 7
                if w2 == 3:
                    depth += 1
                elif w2 == 4:
                    depth -= 1
                elif w2 == 0:
                    _, i = _read_varint(buf, i, n)
                elif w2 == 2:
                    l2, i = _read_varint(buf, i, n)
                    i += l2
                elif w2 == 1:
                    i += 4
                else:
                    i += 8
            yield fn, wt, None, buf[start:i]
        else:
            raise ValueError(f"invalid wire type {wt} on field {fn}")


def _decode_delta_zigzag(buf: bytes) -> list[int]:
    """Decode a packed field of DELTA-coded zigzag sint values.

    (Packed id/lat/lon/memids/refs fields. First value is absolute, each
    subsequent encodes the delta from the previous — per osmformat.proto.)
    """
    out: list[int] = []
    prev = 0
    i = 0
    n = len(buf)
    append = out.append
    while i < n:
        r, i = _read_varint(buf, i, n)
        prev += (r >> 1) ^ -(r & 1)
        append(prev)
    return out


def _decode_plain(buf: bytes) -> list[int]:
    """Decode a packed field of plain (unsigned) varint values."""
    out: list[int] = []
    i = 0
    n = len(buf)
    append = out.append
    while i < n:
        r, i = _read_varint(buf, i, n)
        append(r)
    return out


# ---------------------------------------------------------------------------
# blob-level reading
# ---------------------------------------------------------------------------

def _decompress(blob: bytes) -> bytes:
    """Parse the Blob message and return its (decompressed) payload bytes."""
    for fn, wt, v, p in _parse_fields(blob):
        if wt != 2:
            continue
        if fn == 1:             # raw
            return p
        if fn == 3:             # zlib (current Geofabrik files)
            return zlib.decompressobj().decompress(p)
        if fn == 4:             # lzma
            import lzma
            return lzma.decompress(p)
        if fn == 6:
            raise NotImplementedError("lz4-compressed block (needs the `lz4` package)")
        if fn == 7:
            raise NotImplementedError("zstd-compressed block (needs the `zstandard` package)")
    return b""


def _zigzag_all(vals: dict) -> dict:
    """Map of field_no → zigzag-decoded value (for varint fields of a message)."""
    return {k: (v >> 1) ^ -(v & 1) for k, v in vals.items()}


# ---------------------------------------------------------------------------
# per-message parsers (module-level; shared by PbfReader.walk and the
# convenience generators)
# ---------------------------------------------------------------------------

def _tags_from(st: list[bytes], keys, vals) -> dict:
    """string-table indices → {tag: value} dict (empty dict if no keys)."""
    if not keys:
        return {}
    out: dict = {}
    for k, v in zip(keys, vals):
        kk = st[k].decode("utf-8", "replace") if k < len(st) else ""
        vv = st[v].decode("utf-8", "replace") if v < len(st) else ""
        out[kk] = vv
    return out


def _parse_dense(prim: bytes, st: list[bytes], scale: float,
                 lat_off: int, lon_off: int, kv_plain: bool) -> Iterator[tuple]:
    """Yield ("node", (id, lat, lon, tags)) for each node in a DenseNodes group.

    `keys_vals` is a single stream for the whole group: for every node, a run
    of (key, value) string-table pairs, terminated by a 0 delimiter. The
    stream position therefore PERSISTS across nodes (a per-node reset would
    silently re-assign node #0's tags to every later node in the group).
    """
    ids = lats = lons = kv = None
    for fn, wt, v, p in _parse_fields(prim):
        if fn == 1 and wt == 2:
            ids = _decode_delta_zigzag(p)
        elif fn == 8 and wt == 2:
            lats = _decode_delta_zigzag(p)
        elif fn == 9 and wt == 2:
            lons = _decode_delta_zigzag(p)
        elif fn == 10 and wt == 2:
            # current osmium (1.16, Geofabrik 2026) writes PLAIN varints;
            # classic older osmium delta/zigzag-encoded them.
            kv = _decode_plain(p) if kv_plain else _decode_delta_zigzag(p)
    if ids is None:
        return
    nk = len(ids)
    kl = len(kv) if kv is not None else 0
    j = 0
    for i in range(nk):
        tags: dict = {}
        while j < kl:
            k = kv[j]
            if k == 0:            # end of this node's tag run
                j += 1
                break
            v = kv[j + 1] if j + 1 < kl else 0
            kk = st[k].decode("utf-8", "replace") if k < len(st) else ""
            vv = st[v].decode("utf-8", "replace") if v < len(st) else ""
            tags[kk] = vv
            j += 2
        if lats is not None and i < len(lats):
            lat = (lats[i] + lat_off) * scale
            lon = (lons[i] + lon_off) * scale if lons is not None and i < len(lons) else None
        else:
            lat = lon = None
        yield ("node", (ids[i], lat, lon, tags))


def _parse_node(prim: bytes, st: list[bytes], scale: float) -> tuple | None:
    """Parse one classic (non-dense) Node message → ("node", (id, lat, lon, tags))."""
    nid = None
    lat = lon = None
    keys = vals = None
    for fn, wt, v, p in _parse_fields(prim):
        if fn == 1 and wt == 0:
            nid = _zigzag(v)
        elif fn == 2 and wt == 2:
            keys = _decode_plain(p)
        elif fn == 3 and wt == 2:
            vals = _decode_plain(p)
        elif fn == 8 and wt == 0:
            lat = _zigzag(v) * scale          # single nodes are absolute (no offsets)
        elif fn == 9 and wt == 0:
            lon = _zigzag(v) * scale
    if nid is None:
        return None
    return ("node", (nid, lat, lon, _tags_from(st, keys, vals)))


def _parse_way(prim: bytes, st: list[bytes]) -> tuple | None:
    """Parse a Way message → ("way", (id, refs, tags)); None if it has no refs."""
    wid = None
    refs = None
    keys = vals = None
    for fn, wt, v, p in _parse_fields(prim):
        if fn == 1 and wt == 0:
            wid = v
        elif fn == 2 and wt == 2:
            keys = _decode_plain(p)
        elif fn == 3 and wt == 2:
            vals = _decode_plain(p)
        elif fn == 8 and wt == 2:
            refs = _decode_delta_zigzag(p)
        # packed lat/lon (fields 9/10, LocationsOnWays) intentionally ignored —
        # Geofabrik writes node coords in the node section, not on ways.
    if refs is None:
        return None
    return ("way", (wid, refs, _tags_from(st, keys, vals)))


def _parse_relation(prim: bytes, st: list[bytes]) -> tuple | None:
    """Parse a Relation → ("relation", (id, memids, roles, types, tags)).

    roles are string-table indices → decoded to strings here; types are
    MemberType enums (0=NODE 1=WAY 2=RELATION). Both packed PLAIN. If
    shorter than memids, pad with 0 (empty role / NODE type) per proto.
    """
    rid = None
    roles = memids = types = None
    keys = vals = None
    for fn, wt, v, p in _parse_fields(prim):
        if fn == 1 and wt == 0:
            rid = v
        elif fn == 2 and wt == 2:
            keys = _decode_plain(p)
        elif fn == 3 and wt == 2:
            vals = _decode_plain(p)
        elif fn == 8 and wt == 2:
            roles = _decode_plain(p)
        elif fn == 9 and wt == 2:
            memids = _decode_delta_zigzag(p)
        elif fn == 10 and wt == 2:
            types = _decode_plain(p)
    if not memids:
        return None
    n = len(memids)
    if roles is None or len(roles) < n:
        roles = (roles or []) + [0] * (n - len(roles or []))
    if types is None or len(types) < n:
        types = (types or []) + [0] * (n - len(types or []))
    roles = [st[i].decode("utf-8", "replace") if i < len(st) else "" for i in roles]
    return ("relation", (rid, memids, roles, types, _tags_from(st, keys, vals)))


def _iter_groups(dec: bytes) -> Iterator[tuple[str, bytes]]:
    """Yield (kind, primitive_bytes) for every primitive in a PrimitiveBlock.

    kind ∈ {"node", "dense", "way", "relation"}; change-set groups are skipped.
    """
    for fn, wt, v, p in _parse_fields(dec):
        if fn != 2 or wt != 2:      # field 2 = repeated primitivegroup
            continue
        for gfn, gwt, gv, gp in _parse_fields(p):
            if gfn == 1 and gwt == 2:
                yield "node", gp
            elif gfn == 2 and gwt == 2:
                yield "dense", gp
            elif gfn == 3 and gwt == 2:
                yield "way", gp
            elif gfn == 4 and gwt == 2:
                yield "relation", gp


def _block_context(dec: bytes) -> tuple[list[bytes], float, int, int]:
    """Per-block context: (stringtable, degrees-per-unit, lat_offset, lon_offset)."""
    st: list[bytes] = []
    gran = 100
    lat_off = 0
    lon_off = 0
    for fn, wt, v, p in _parse_fields(dec):
        if fn == 1 and wt == 2:                    # StringTable
            for f2, w2, v2, p2 in _parse_fields(p):
                if f2 == 1 and w2 == 2:
                    st.append(p2)
        elif fn == 17 and wt == 0:
            gran = v
        elif fn == 19 and wt == 0:
            lat_off = v
        elif fn == 20 and wt == 0:
            lon_off = v
    return st, gran / 1e9, lat_off, lon_off


# ---------------------------------------------------------------------------
# the reader
# ---------------------------------------------------------------------------

class PbfReader:
    """A streaming reader over an OSM PBF file (whole file read into memory).

    Attributes
    ----------
    header : dict
        {"bbox": (left, right, top, bottom) in nanodegrees or None,
         "required_features": [str], "optional_features": [str],
         "writingprogram": str | None, "source": str | None}
    """

    def __init__(self, path: str, *, dense_kv_plain: bool = True):
        """
        Parameters
        ----------
        path
            Path to the .osm.pbf file.
        dense_kv_plain
            Current osmium (1.16, Geofabrik 2026) writes DenseNodes.keys_vals
            as PLAIN varints. Classic older osmium delta/zigzag-encoded them.
            Set False if tags come out garbage from a pre-2025 file.
        """
        self.path = path
        self.dense_kv_plain = dense_kv_plain
        self.header: dict = {}
        with open(path, "rb") as f:
            data = f.read()
        self._data = data
        self._n = len(data)
        off = 8 if data[:3] == b"PBF" and len(data) > 3 and data[3] == 1 else 0
        self._start_off = off
        self._off = off
        self._parse_header_block()

    # -- header -------------------------------------------------------------
    def _parse_header_block(self) -> None:
        """Read the first frame; it MUST be an OSMHeader blob."""
        data, n, off = self._data, self._n, self._off
        if off + 4 > n:
            raise ValueError("empty file")
        hl = struct.unpack(">I", data[off:off + 4])[0]
        if off + 4 + hl > n:
            raise ValueError("truncated header frame")
        typ = None
        dsz = None
        for fn, wt, v, p in _parse_fields(data[off + 4:off + 4 + hl]):
            if fn == 1 and wt == 2:
                typ = p
            elif fn == 3 and wt == 0:
                dsz = v
        if typ != b"OSMHeader":
            raise ValueError(f"first blob is {typ!r}, expected OSMHeader")
        blob_start = off + 4 + hl
        self._off = blob_start + (dsz or 0)
        dec = _decompress(data[blob_start:blob_start + dsz]) if dsz else b""

        bbox = None
        req: list[str] = []
        opt: list[str] = []
        wp = src = None
        for fn, wt, v, p in _parse_fields(dec):
            if fn == 1 and wt == 2:                      # HeaderBBox (sint64 x4)
                vals = {}
                for f2, w2, v2, p2 in _parse_fields(p):
                    if w2 == 0:
                        vals[f2] = (v2 >> 1) ^ -(v2 & 1)
                if len(vals) == 4:
                    bbox = tuple(vals[k] for k in (1, 2, 3, 4))
            elif fn == 4 and wt == 2:
                req.append(p.decode("utf-8", "replace"))
            elif fn == 5 and wt == 2:
                opt.append(p.decode("utf-8", "replace"))
            elif fn == 16 and wt == 2:
                wp = p.decode("utf-8", "replace")
            elif fn == 17 and wt == 2:
                src = p.decode("utf-8", "replace")
        self.header = {"bbox": bbox, "required_features": req,
                       "optional_features": opt, "writingprogram": wp,
                       "source": src}

    # -- lifecycle -----------------------------------------------------------
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def close(self) -> None:
        self._data = None

    def reset(self) -> None:
        """Rewind to the first data block (enables a second full pass)."""
        self._off = self._start_off

    # -- block stream --------------------------------------------------------
    def blocks(self) -> Iterator[tuple[bytes, bytes]]:
        """Yield (blob_type, decoded_primitive_bytes) for each OSMData blob.

        Resumes from `self._off` and records the position when exhausted.
        Non-OSMData blob types are skipped (a healthy PBF has none).
        """
        data, n, off = self._data, self._n, self._off
        while off + 4 <= n:
            hl = struct.unpack(">I", data[off:off + 4])[0]
            if off + 4 + hl > n:
                break
            dsz = None
            typ = None
            for fn, wt, v, p in _parse_fields(data[off + 4:off + 4 + hl]):
                if fn == 1 and wt == 2:
                    typ = p
                elif fn == 3 and wt == 0:
                    dsz = v
            if dsz is None:
                break
            off += 4 + hl
            if typ == b"OSMData":
                yield typ, _decompress(data[off:off + dsz])
            off += dsz
        self._off = off

    # -- the practical APIs ----------------------------------------------------
    def _iter_primitives(self, kinds: set[str]) -> Iterator[tuple[str, tuple]]:
        """Single pass yielding (kind, object_tuple) for the requested kinds.

        kinds ⊆ {"node", "way", "relation"}; unrequested kinds are skipped
        *before* parsing (a dense node group is not decoded if you only want
        ways, etc.).
        """
        for _typ, dec in self.blocks():
            st, scale, lat_off, lon_off = _block_context(dec)
            for kind, prim in _iter_groups(dec):
                obj_kind = "node" if kind == "dense" else kind
                if obj_kind not in kinds:
                    continue
                if kind == "dense":
                    yield from _parse_dense(prim, st, scale, lat_off, lon_off,
                                            self.dense_kv_plain)
                elif kind == "node":
                    obj = _parse_node(prim, st, scale)
                    if obj is not None:
                        yield obj
                elif kind == "way":
                    obj = _parse_way(prim, st)
                    if obj is not None:
                        yield obj
                else:  # relation
                    obj = _parse_relation(prim, st)
                    if obj is not None:
                        yield obj

    def walk(self,
             on_node: Callable | None = None,
             on_way: Callable | None = None,
             on_relation: Callable | None = None) -> None:
        """Single pass over the file with per-class callbacks.

        Callback signatures (any may be None to skip that object class):
            on_node(id, lat_deg, lon_deg, tags)
            on_way(way_id, refs, tags)                refs: list[int] node ids
            on_relation(rel_id, memids, roles, types, tags)
                roles: string-table-decoded strings; types: MemberType ints
        """
        kinds = set()
        if on_node is not None:
            kinds.add("node")
        if on_way is not None:
            kinds.add("way")
        if on_relation is not None:
            kinds.add("relation")
        if not kinds:
            return
        for kind, obj in self._iter_primitives(kinds):
            if kind == "node":
                on_node(*obj)
            elif kind == "way":
                on_way(*obj)
            else:
                on_relation(*obj)

    def nodes(self) -> Iterator[tuple[int, float, float, dict]]:
        """Yield (id, lat_deg, lon_deg, tags) for every node (full pass)."""
        for _kind, obj in self._iter_primitives({"node"}):
            yield obj

    def ways(self) -> Iterator[tuple[int, list[int], dict]]:
        """Yield (id, refs, tags) for every way (full pass)."""
        for _kind, obj in self._iter_primitives({"way"}):
            yield obj

    def relations(self) -> Iterator[tuple[int, list[int], list[str], list[int], dict]]:
        """Yield (id, memids, roles, types, tags) for every relation (full pass)."""
        for _kind, obj in self._iter_primitives({"relation"}):
            yield obj
