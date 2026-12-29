"""Named X mesh reader: binary/text/MSZIP; default Frame transforms only.
No animation evaluation, no executable model plugins, no whole-game extraction.
"""

import struct, zlib, re, math, collections


def identity():
    return [[float(i == j) for j in range(4)] for i in range(4)]


def mul(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(4)) for j in range(4)] for i in range(4)]


def tokens(raw):
    if len(raw) > 64_000_000 or raw[:4] != b"xof ":
        raise ValueError("模型格式或大小不支援")
    form = raw[8:12]
    if form in (b"bzip", b"tzip"):
        pos = 22
        chunks = []
        dictionary = b""
        total = 0
        while pos + 3 < len(raw):
            n = struct.unpack_from("<H", raw, pos)[0]
            if raw[pos + 2 : pos + 4] != b"CK" or pos + 4 + n > len(raw) + 2:
                raise ValueError("MSZIP block不完整")
            pos += 4
            dec = (
                zlib.decompressobj(-15, zdict=dictionary) if dictionary else zlib.decompressobj(-15)
            )
            part = dec.decompress(raw[pos : pos + n], 64_000_001 - total)
            total += len(part)
            if total > 64_000_000:
                raise ValueError("模型解壓超過64MB")
            chunks.append(part)
            dictionary = part[-32768:]
            pos += n
        raw = raw[:8] + (b"bin " if form == b"bzip" else b"txt ") + raw[12:16] + b"".join(chunks)
        form = raw[8:12]
    result = []
    if form == b"bin ":
        pos = 16
        while pos < len(raw):
            typ = struct.unpack_from("<H", raw, pos)[0]
            pos += 2
            value = None
            if typ in (1, 2):
                n = struct.unpack_from("<I", raw, pos)[0]
                pos += 4
                value = raw[pos : pos + n].decode("ascii", "replace")
                pos += n
            elif typ == 3:
                value = (struct.unpack_from("<I", raw, pos)[0],)
                pos += 4
            elif typ == 5:
                pos += 16
            elif typ in (6, 7):
                n = struct.unpack_from("<I", raw, pos)[0]
                pos += 4
                if n > 16_000_000 or pos + n * 4 > len(raw):
                    raise ValueError("X數值區塊長度不合法")
                value = struct.unpack_from("<" + str(n) + ("I" if typ == 6 else "f"), raw, pos)
                pos += 4 * n
            elif typ not in list(range(10, 21)) + [31] + list(range(40, 53)):
                raise ValueError("未知X token " + str(typ))
            result.append((typ, value))
    elif form == b"txt ":
        text = raw[16:].decode("ascii", "replace")
        text = re.sub(r"/\*[\s\S]*?\*/|//[^\r\n]*", "", text)
        pattern = r'"(?:\\.|[^"\\])*"|[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?|[A-Za-z_$~][^\s{};,<>\[\]"]*|[{};,]'
        for m in re.finditer(pattern, text):
            v = m[0]
            if v in "{};,":
                result.append(({"{": 10, "}": 11, ";": 19, ",": 20}[v], None))
            elif v.startswith('"'):
                result.append((2, v[1:-1]))
            elif re.fullmatch(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?", v):
                result.append((8, (float(v),)))
            else:
                result.append((1, v))
    else:
        raise ValueError("不支援X格式 " + repr(form))
    return result


class Document:
    def __init__(self, raw):
        self.tx = tokens(raw)
        tx = self.tx
        self.pairs = {}
        stack = []
        for i, (t, v) in enumerate(tx):
            if t == 10:
                stack.append(i)
            elif t == 11:
                if not stack:
                    raise ValueError("X括號不平衡")
                self.pairs[stack.pop()] = i
        if stack:
            raise ValueError("X括號不完整")
        self.blocks = []
        kinds = {
            "Mesh",
            "MeshNormals",
            "MeshTextureCoords",
            "MeshMaterialList",
            "Material",
            "Frame",
            "FrameTransformMatrix",
        }
        for i, (t, v) in enumerate(tx):
            if (
                t != 1
                or v not in kinds
                or (i and (tx[i - 1][0] == 31 or tx[i - 1] == (1, "template")))
            ):
                continue
            b = i + 1
            label = None
            if b < len(tx) and tx[b][0] in (1, 2):
                label = tx[b][1]
                b += 1
            if b < len(tx) and tx[b][0] == 10:
                self.blocks.append(dict(kind=v, name=label, start=i, brace=b, end=self.pairs[b]))
        self.meshes = {b["name"]: b for b in self.blocks if b["kind"] == "Mesh" and b["name"]}
        counts = collections.Counter(
            b["name"] for b in self.blocks if b["kind"] == "Mesh" and b["name"]
        )
        self.duplicates = {n for n, c in counts.items() if c > 1}
        self.materials = {
            b["name"]: b for b in self.blocks if b["kind"] == "Material" and b["name"]
        }

    def prefix(self, b):
        nums = []
        i = b["brace"] + 1
        while i < b["end"] and self.tx[i][0] in (3, 6, 7, 8, 19, 20):
            if self.tx[i][0] in (3, 6, 7, 8):
                nums.extend(self.tx[i][1])
            i += 1
        return nums, i

    def child(self, b, kind):
        return next(
            (c for c in self.blocks if c["kind"] == kind and b["brace"] < c["start"] < b["end"]),
            None,
        )

    def read(self, name):
        if name in self.duplicates:
            raise ValueError("X內有同名網格，無法唯一對應：" + name)
        b = self.meshes.get(name)
        if not b:
            raise ValueError("WB有此物件，但X內找不到同名網格：" + name)
        nums, _ = self.prefix(b)
        nv = int(nums[0])
        off = 1 + nv * 3
        if not 0 < nv <= 1_000_000 or off >= len(nums):
            raise ValueError("網格頂點數不合法")
        vs = [list(map(float, nums[1 + i * 3 : 4 + i * 3])) for i in range(nv)]
        nf = int(nums[off])
        pos = off + 1
        polys = []
        for _ in range(nf):
            count = int(nums[pos])
            p = list(map(int, nums[pos + 1 : pos + 1 + count]))
            pos += count + 1
            if count < 3 or len(p) != count or min(p) < 0 or max(p) >= nv:
                raise ValueError("網格面索引不合法")
            polys.append(p)
        ub = self.child(b, "MeshTextureCoords")
        uv = [[0.0, 0.0] for _ in vs]
        if ub:
            un, _ = self.prefix(ub)
            if int(un[0]) != nv:
                raise ValueError("UV數與頂點數不一致")
            uv = [list(map(float, un[1 + i * 2 : 3 + i * 2])) for i in range(nv)]
        mb = self.child(b, "MeshMaterialList")
        mids = [0] * nf
        names = []
        material_values = []
        if mb:
            mn, first = self.prefix(mb)
            nmat = int(mn[0])
            count = int(mn[1])
            mids = list(map(int, mn[2 : 2 + count]))
            mids = mids * nf if count == 1 and nf > 1 else mids
            if len(mids) != nf:
                raise ValueError("材質面索引數不一致")
            q = first
            inline_values = {}
            while q < mb["end"]:
                if (
                    self.tx[q][0] == 10
                    and q + 2 < len(self.tx)
                    and self.tx[q + 1][0] in (1, 2)
                    and self.tx[q + 2][0] == 11
                ):
                    names.append(self.tx[q + 1][1])
                    q += 3
                elif self.tx[q] == (1, "Material"):
                    inline = next(c for c in self.blocks if c["start"] == q)
                    inline_values[len(names)] = self.prefix(inline)[0][:11]
                    names.append(inline["name"])
                    q = inline["end"] + 1
                else:
                    q += 1
            if len(names) != nmat or any(i < 0 or i >= nmat for i in mids):
                raise ValueError("材质槽数量或索引无效")
            for slot, m in enumerate(names):
                block = self.materials.get(m)
                vals = inline_values.get(slot) or (
                    self.prefix(block)[0][:11] if block else [1, 1, 1, 1, 0, 0, 0, 0, 0, 0, 0]
                )
                material_values.append(vals)
        frame_nodes = sorted(
            [f for f in self.blocks if f["kind"] == "Frame" and f["start"] < b["start"] < f["end"]],
            key=lambda f: f["end"] - f["start"],
        )
        matrix = identity()
        for f in frame_nodes:
            transforms = [
                c
                for c in self.blocks
                if c["kind"] == "FrameTransformMatrix"
                and f["brace"] < c["start"] < f["end"]
                and not any(
                    d["kind"] == "Frame"
                    and f["brace"] < d["start"] < c["start"] < d["end"] < f["end"]
                    for d in self.blocks
                )
            ]
            if transforms:
                vals = self.prefix(transforms[0])[0]
                if len(vals) != 16:
                    raise ValueError("Frame矩陣不完整")
                matrix = mul(matrix, [vals[i * 4 : i * 4 + 4] for i in range(4)])
        if frame_nodes:
            vs = [
                [sum([*v, 1.0][k] * matrix[k][j] for k in range(4)) for j in range(3)] for v in vs
            ]
        # Original normals are indexed separately; use the transformed per-face normal
        # only if authored normals are absent. Inverse transpose handles scaled Frames.
        nb = self.child(b, "MeshNormals")
        normals = None
        npolys = None
        if nb:
            nn, _ = self.prefix(nb)
            count = int(nn[0])
            off = 1 + count * 3
            normals = [list(map(float, nn[1 + i * 3 : 4 + i * 3])) for i in range(count)]
            npolys = []
            q = off + 1
            if int(nn[off]) != nf:
                raise ValueError("法向量面數不一致")
            for _ in range(nf):
                n = int(nn[q])
                npolys.append(list(map(int, nn[q + 1 : q + 1 + n])))
                q += n + 1
            if frame_nodes:
                m = matrix
                det = (
                    m[0][0] * (m[1][1] * m[2][2] - m[1][2] * m[2][1])
                    - m[0][1] * (m[1][0] * m[2][2] - m[1][2] * m[2][0])
                    + m[0][2] * (m[1][0] * m[2][1] - m[1][1] * m[2][0])
                )
                if abs(det) < 1e-12:
                    raise ValueError("Frame含不可逆縮放")
                # Explicit inverse-transpose via cross products (row-vector convention).
                rows = [m[i][:3] for i in range(3)]

                def cross(a, b):
                    return [
                        a[1] * b[2] - a[2] * b[1],
                        a[2] * b[0] - a[0] * b[2],
                        a[0] * b[1] - a[1] * b[0],
                    ]

                cof = [cross(rows[1], rows[2]), cross(rows[2], rows[0]), cross(rows[0], rows[1])]
                normals = [
                    [sum(n[k] * cof[k][j] / det for k in range(3)) for j in range(3)]
                    for n in normals
                ]
        if any(not math.isfinite(x) for v in vs + uv + (normals or []) for x in v):
            raise ValueError("模型數值不是有限數")
        m = matrix
        det = (
            m[0][0] * (m[1][1] * m[2][2] - m[1][2] * m[2][1])
            - m[0][1] * (m[1][0] * m[2][2] - m[1][2] * m[2][0])
            + m[0][2] * (m[1][0] * m[2][1] - m[1][1] * m[2][0])
        )
        return dict(
            vertices=vs,
            polygons=polys,
            uv=uv,
            normals=normals,
            normal_polygons=npolys,
            material_slots=mids,
            material_names=names,
            material_values=material_values,
            frames=[f["name"] for f in frame_nodes],
            matrix=matrix,
            flip_winding=det < 0,
        )
