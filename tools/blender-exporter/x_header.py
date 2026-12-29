"""Generate the binary DirectX .x template declarations. No assets are read."""

from struct import pack
from uuid import UUID

# name, standard template GUID, typed fields. '*' permits additional children.
TEMPLATES = [
    ("ColorRGBA", "35ff44e0-6c7c-11cf-8f52-0040333594a3", "F:red F:green F:blue F:alpha"),
    ("ColorRGB", "d3e16e81-7835-11cf-8f52-0040333594a3", "F:red F:green F:blue"),
    (
        "Material",
        "3d82ab4d-62da-11cf-ab39-0020af71e433",
        "ColorRGBA:faceColor F:power ColorRGB:specularColor ColorRGB:emissiveColor *",
    ),
    ("TextureFilename", "a42790e1-7810-11cf-8f52-0040333594a3", "S:filename"),
    ("Vector", "3d82ab5e-62da-11cf-ab39-0020af71e433", "F:x F:y F:z"),
    (
        "MeshFace",
        "3d82ab5f-62da-11cf-ab39-0020af71e433",
        "D:nFaceVertexIndices D:faceVertexIndices:nFaceVertexIndices",
    ),
    (
        "Mesh",
        "3d82ab44-62da-11cf-ab39-0020af71e433",
        "D:nVertices Vector:vertices:nVertices D:nFaces MeshFace:faces:nFaces *",
    ),
    (
        "MeshNormals",
        "f6f23f43-7686-11cf-8f52-0040333594a3",
        "D:nNormals Vector:normals:nNormals D:nFaceNormals MeshFace:faceNormals:nFaceNormals",
    ),
    ("Coords2d", "f6f23f44-7686-11cf-8f52-0040333594a3", "F:u F:v"),
    (
        "MeshTextureCoords",
        "f6f23f40-7686-11cf-8f52-0040333594a3",
        "D:nTextureCoords Coords2d:textureCoords:nTextureCoords",
    ),
    (
        "MeshMaterialList",
        "f6f23f42-7686-11cf-8f52-0040333594a3",
        "D:nMaterials D:nFaceIndexes D:faceIndexes:nFaceIndexes @Material",
    ),
    (
        "VertexElement",
        "f752461c-1e23-48f6-b9f8-8350850f336f",
        "D:Type D:Method D:Usage D:UsageIndex",
    ),
    (
        "DeclData",
        "bf22e553-292c-4781-9fea-62bd554bdd93",
        "D:nElements VertexElement:Elements:nElements D:nDWords D:data:nDWords",
    ),
]


def header():
    def token(n):
        return pack("<H", n)

    def name(s):
        return pack("<HI", 1, len(s)) + s.encode("ascii")

    def guid(s):
        return token(5) + UUID(s).bytes_le

    types = {"D": token(41), "F": token(42), "S": token(49)}
    guids = {n: g for n, g, _ in TEMPLATES}
    data = bytearray(b"xof 0303bin 0032")
    for n, g, layout in TEMPLATES:
        data += token(31) + name(n) + token(10) + guid(g)
        for field in layout.split():
            if field == "*":
                data += token(14) + token(18) * 3 + token(15)
            elif field.startswith("@"):
                data += token(14) + name(field[1:]) + guid(guids[field[1:]]) + token(15)
            else:
                kind, key, *size = field.split(":")
                if size:
                    data += token(52)
                data += types.get(kind, name(kind)) + name(key)
                if size:
                    data += token(14) + name(size[0]) + token(15)
                data += token(20)
        data += token(11)
    return bytes(data)
