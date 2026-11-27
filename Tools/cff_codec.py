"""Нативный кодек 3D-моделей Sea Dogs 1.061 (.cff — Cyclone Final Format) + генератор BSP_Tree.

Поддерживает:
- чтение любых .cff (города, интерьеры, острова, корабли, патчи ходьбы, анимированные персонажи),
- компиляцию новых 3D-мешей в .cff с автоматическим квантованием int16 и расчётом радиусов,
- генерацию валидного BSP_Tree (type=1), проверенного против ENGINE.exe (0x403db0),
- перенос покадровых 531-кадровых анимаций сегментов на новые 3D-модели персонажей.
"""
from __future__ import annotations

import math
import struct
from dataclasses import dataclass, field


@dataclass
class CffAnimFrame:
    tx: float
    ty: float
    tz: float
    rx: float
    ry: float
    rz: float
    frame: float


@dataclass
class CffMesh:
    name: str  # до 4 ASCII символов
    tex_index: int
    # Вершины в мировых координатах Sea Dogs (X, Y-вверх, Z), UV (u, v), цвет (r, g, b 0..255)
    vertices: list[tuple[float, float, float, float, float, int, int, int]]
    # Треугольники (i0, i1, i2) в порядке файла .cff
    faces: list[tuple[int, int, int]]
    anim_frames: list[CffAnimFrame] = field(default_factory=list)
    origin: tuple[float, float, float] | None = None
    radius: float | None = None
    unknown_flag: int = 0


@dataclass
class CffModel:
    textures: list[str]
    meshes: list[CffMesh]  # LOD 0
    materials: list[tuple[tuple[int, ...], list[tuple[int, float, int, int, int]]]] | None = None
    lod_dist: float = 0.0
    build_bsp: bool = False
    raw_bsp: bytes | None = None


def read_cff(path: str) -> CffModel:
    """Читает существующий .cff файл Sea Dogs 1.061 в CffModel."""
    data = open(path, "rb").read()
    ox, oy, oz, sx, sy, sz, ntex, nmat, nlod, bsp_off, lod_dist = struct.unpack_from(
        "<ffffffIIIIf", data, 0
    )
    off = 44
    textures = []
    for _ in range(ntex):
        ln = data[off]
        off += 1
        textures.append(data[off : off + ln].decode("cp1251", "replace"))
        off += ln

    materials = []
    for _ in range(nmat):
        hdr = struct.unpack_from("<10I", data, off)
        off += 40
        sub = []
        for _ in range(hdr[9]):
            sub.append(struct.unpack_from("<IfIII", data, off))
            off += 20
        materials.append((hdr, sub))

    meshes: list[CffMesh] = []
    for lod_i in range(nlod):
        mc, _zero = struct.unpack_from("<II", data, off)
        off += 8
        lod_meshes = []
        for _ in range(mc):
            mx, my, mz, uvd, rad, ti, vc, fc, unk, akc = struct.unpack_from(
                "<fffffIIIII", data, off
            )
            mname = data[off + 40 : off + 44].decode("ascii", "replace")
            off += 44
            verts = []
            for _ in range(vc):
                vx, vy, vz, u, v, r, g, b = struct.unpack_from("<hhhhhBBB", data, off)
                off += 13
                px = ox + vx * sx / 32767.0
                py = oy + vy * sy / 32767.0
                pz = oz + vz * sz / 32767.0
                fu = (u / uvd) if uvd != 0.0 else 0.0
                fv = (v / uvd) if uvd != 0.0 else 0.0
                verts.append((px, py, pz, fu, fv, r, g, b))
            faces = []
            if vc <= 256:
                for _ in range(fc):
                    faces.append(struct.unpack_from("<BBB", data, off))
                    off += 3
            else:
                for _ in range(fc):
                    faces.append(struct.unpack_from("<HHH", data, off))
                    off += 6
            anims = []
            for _ in range(akc):
                tx, ty, tz, rx, ry, rz, fr = struct.unpack_from("<fffffff", data, off)
                off += 28
                anims.append(CffAnimFrame(tx, ty, tz, rx, ry, rz, fr))
            lod_meshes.append(
                CffMesh(
                    name=mname,
                    tex_index=ti,
                    vertices=verts,
                    faces=faces,
                    anim_frames=anims,
                    origin=(mx, my, mz),
                    radius=rad,
                    unknown_flag=unk,
                )
            )
        if lod_i == 0:
            meshes = lod_meshes

    raw_bsp = data[bsp_off:] if (0 < bsp_off < len(data)) else None
    return CffModel(
        textures=textures,
        meshes=meshes,
        materials=materials,
        lod_dist=lod_dist,
        build_bsp=raw_bsp is not None,
        raw_bsp=raw_bsp,
    )


def _tri_plane(p0, p1, p2):
    ax, ay, az = p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]
    bx, by, bz = p2[0] - p0[0], p2[1] - p0[1], p2[2] - p0[2]
    nx = ay * bz - az * by
    ny = az * bx - ax * bz
    nz = ax * by - ay * bx
    ln = math.sqrt(nx * nx + ny * ny + nz * nz)
    if ln < 1e-10:
        return None
    nx /= ln
    ny /= ln
    nz /= ln
    d = -(nx * p0[0] + ny * p0[1] + nz * p0[2])
    return (nx, ny, nz, d)


def build_bsp_section(meshes: list[CffMesh], max_depth: int = 40) -> bytes:
    """Строит нативную секцию BSP_Tree (type=1), совместимую с ENGINE.exe LoadBSP (0x403db0).

    Возвращает байты секции: 20-байтный заголовок (type=1, c1, c2, c3, dsz) + узлы.
    """
    # Собираем все невырожденные треугольники с мировыми координатами
    tris: list[tuple[int, tuple[float, float, float], tuple[float, float, float], tuple[float, float, float], tuple[float, float, float, float]]] = []
    for mi, m in enumerate(meshes):
        vs = m.vertices
        for fi, (i0, i1, i2) in enumerate(m.faces):
            p0 = vs[i0][:3]
            p1 = vs[i1][:3]
            p2 = vs[i2][:3]
            pl = _tri_plane(p0, p1, p2)
            if pl is None:
                continue
            fid = (mi << 16) | fi
            tris.append((fid, p0, p1, p2, pl))

    if not tris:
        return b""

    eps = 1e-3

    # Строим дерево узлов: каждый узел [faces_list, left_node, right_node]
    def build_node(tri_list, depth):
        n = len(tri_list)
        if n == 0:
            return None

        # Если глубина большая или мало треугольников — выбираем первый
        if n <= 3 or depth >= max_depth:
            pivot = tri_list[0]
        else:
            # Выбираем лучший разделитель из равномерной выборки до 12 кандидатов
            step = max(1, n // 12)
            best_score = 10**18
            pivot = tri_list[0]
            sample = tri_list[::step][:12]
            for cand in sample:
                nx, ny, nz, dd = cand[4]
                front = back = splits = copl = 0
                for t in tri_list:
                    d0 = nx * t[1][0] + ny * t[1][1] + nz * t[1][2] + dd
                    d1 = nx * t[2][0] + ny * t[2][1] + nz * t[2][2] + dd
                    d2 = nx * t[3][0] + ny * t[3][1] + nz * t[3][2] + dd
                    mx_d = max(d0, d1, d2)
                    mn_d = min(d0, d1, d2)
                    if mx_d <= eps and mn_d >= -eps:
                        copl += 1
                    elif mn_d >= -eps:
                        front += 1
                    elif mx_d <= eps:
                        back += 1
                    else:
                        splits += 1
                score = abs(front - back) + splits * 4 - copl
                if score < best_score:
                    best_score = score
                    pivot = cand

        nx, ny, nz, dd = pivot[4]
        coplanar = [pivot[0]]
        front_list = []
        back_list = []

        for t in tri_list:
            if t[0] == pivot[0]:
                continue
            d0 = nx * t[1][0] + ny * t[1][1] + nz * t[1][2] + dd
            d1 = nx * t[2][0] + ny * t[2][1] + nz * t[2][2] + dd
            d2 = nx * t[3][0] + ny * t[3][1] + nz * t[3][2] + dd
            mx_d = max(d0, d1, d2)
            mn_d = min(d0, d1, d2)
            if mx_d <= eps and mn_d >= -eps:
                coplanar.append(t[0])
            elif mn_d >= -eps:
                front_list.append(t)
            elif mx_d <= eps:
                back_list.append(t)
            else:
                # Пересекает плоскость: если не на пределе глубины, кладём в обе ветки
                if depth < max_depth - 2:
                    front_list.append(t)
                    back_list.append(t)
                else:
                    # По центроиду, чтобы избежать экспоненциального раздувания
                    cx = (t[1][0] + t[2][0] + t[3][0]) / 3.0
                    cy = (t[1][1] + t[2][1] + t[3][1]) / 3.0
                    cz = (t[1][2] + t[2][2] + t[3][2]) / 3.0
                    if nx * cx + ny * cy + nz * cz + dd >= 0:
                        front_list.append(t)
                    else:
                        back_list.append(t)

        left_child = build_node(front_list, depth + 1)
        right_child = build_node(back_list, depth + 1)
        return [coplanar, left_child, right_child, 0]  # [faces, L, R, mem_off]

    root = build_node(tris, 0)

    # Линеаризуем в pre-order и назначаем mem_off (каждый узел в памяти = 24 + 4*len(faces) байт)
    flat: list[list] = []
    mem_cursor = 0

    def linearize(node):
        nonlocal mem_cursor
        node[3] = mem_cursor
        flat.append(node)
        mem_cursor += 24 + 4 * len(node[0])
        if node[1] is not None:
            linearize(node[1])
        if node[2] is not None:
            linearize(node[2])

    linearize(root)

    body = bytearray()
    c1 = 0  # узлы с потомками или внутренние; главное c1 + c2 == len(flat)
    c2 = 0
    c3 = 0
    for node in flat:
        faces, L, R, _ = node
        l_off = L[3] if L is not None else 0
        r_off = R[3] if R is not None else 0
        if l_off == 0 and r_off == 0:
            c1 += 1
        else:
            c2 += 1
        body += struct.pack("<II", l_off, r_off)
        c3 += len(faces)
        for idx, fid in enumerate(faces):
            val = fid | (0x80000000 if idx == len(faces) - 1 else 0)
            body += struct.pack("<I", val)

    dsz = len(body)
    assert dsz == (c1 + c2) * 8 + c3 * 4
    header = struct.pack("<IIIII", 1, c1, c2, c3, dsz)
    return header + bytes(body)


def write_cff(path: str, model: CffModel, character_mode: bool = False) -> dict:
    """Компилирует CffModel в бинарный файл .cff Sea Dogs 1.061."""
    # Собираем общий bounding box по всем вершинам
    all_x = []
    all_y = []
    all_z = []
    for m in model.meshes:
        for v in m.vertices:
            all_x.append(v[0])
            all_y.append(v[1])
            all_z.append(v[2])
    if not all_x:
        raise ValueError("CffModel has no vertices")

    min_x, max_x = min(all_x), max(all_x)
    min_y, max_y = min(all_y), max(all_y)
    min_z, max_z = min(all_z), max(all_z)

    ox = (min_x + max_x) * 0.5
    oy = (min_y + max_y) * 0.5
    oz = (min_z + max_z) * 0.5
    sx = max((max_x - min_x) * 0.5, 1e-4)
    sy = max((max_y - min_y) * 0.5, 1e-4)
    sz = max((max_z - min_z) * 0.5, 1e-4)

    # Текстуры
    tex_blob = bytearray()
    for tname in model.textures:
        tb = tname.encode("cp1251")
        tex_blob.append(len(tb))
        tex_blob += tb

    # Материалы
    mat_blob = bytearray()
    if model.materials is not None and len(model.materials) == len(model.textures):
        for hdr, sub in model.materials:
            mat_blob += struct.pack("<10I", *hdr)
            for s in sub:
                mat_blob += struct.pack("<IfIII", *s)
        nmat = len(model.materials)
    else:
        nmat = len(model.textures)
        color_flag = 0xFFFFFFFF if character_mode else 0x00FFFFFF
        for ti in range(nmat):
            mat_blob += struct.pack("<10I", 0, 0, 0, 0, 0, 0, 0, color_flag, 0, 1)
            mat_blob += struct.pack("<IfIII", ti, 1.0, 2, 0, 4)

    # LOD 0
    lod_blob = bytearray()
    lod_blob += struct.pack("<II", len(model.meshes), 0)

    # Сохраняем квантованные координаты для точного построения BSP (как увидит ENGINE.exe!)
    quantized_meshes: list[CffMesh] = []

    for m in model.meshes:
        vc = len(m.vertices)
        fc = len(m.faces)
        if vc == 0 or fc == 0:
            raise ValueError(f"Empty mesh '{m.name}'")
        if vc > 65535:
            raise ValueError(f"Mesh '{m.name}' exceeds 65535 vertices ({vc})")

        # Центр и радиус меша
        xs = [v[0] for v in m.vertices]
        ys = [v[1] for v in m.vertices]
        zs = [v[2] for v in m.vertices]
        mx = m.origin[0] if m.origin is not None else (min(xs) + max(xs)) * 0.5
        my = m.origin[1] if m.origin is not None else (min(ys) + max(ys)) * 0.5
        mz = m.origin[2] if m.origin is not None else (min(zs) + max(zs)) * 0.5
        if m.radius is not None:
            rad = m.radius
        else:
            rad = max(
                math.sqrt((v[0] - mx) ** 2 + (v[1] - my) ** 2 + (v[2] - mz) ** 2)
                for v in m.vertices
            )

        max_uv = max(max(abs(v[3]), abs(v[4])) for v in m.vertices)
        uv_delim = 32767.0 / max(max_uv, 1.0)
        # Округляем uv_delim вниз с небольшим запасом, чтобы int16 никогда не переполнялся
        uv_delim = min(uv_delim * 0.99, 16384.0)

        nm4 = m.name.encode("ascii", "replace")[:4].ljust(4, b" ")
        lod_blob += struct.pack(
            "<fffffIIIII",
            mx,
            my,
            mz,
            uv_delim,
            rad,
            m.tex_index,
            vc,
            fc,
            m.unknown_flag,
            len(m.anim_frames),
        )
        lod_blob += nm4

        q_verts = []
        for vx, vy, vz, fu, fv, r, g, b in m.vertices:
            qx = max(-32767, min(32767, int(round((vx - ox) / sx * 32767.0))))
            qy = max(-32767, min(32767, int(round((vy - oy) / sy * 32767.0))))
            qz = max(-32767, min(32767, int(round((vz - oz) / sz * 32767.0))))
            qu = max(-32767, min(32767, int(round(fu * uv_delim))))
            qv = max(-32767, min(32767, int(round(fv * uv_delim))))
            cr = max(0, min(255, int(r)))
            cg = max(0, min(255, int(g)))
            cb = max(0, min(255, int(b)))
            lod_blob += struct.pack("<hhhhhBBB", qx, qy, qz, qu, qv, cr, cg, cb)
            q_verts.append(
                (
                    ox + qx * sx / 32767.0,
                    oy + qy * sy / 32767.0,
                    oz + qz * sz / 32767.0,
                    qu / uv_delim,
                    qv / uv_delim,
                    cr,
                    cg,
                    cb,
                )
            )

        if vc <= 256:
            for i0, i1, i2 in m.faces:
                lod_blob += struct.pack("<BBB", i0, i1, i2)
        else:
            for i0, i1, i2 in m.faces:
                lod_blob += struct.pack("<HHH", i0, i1, i2)

        for af in m.anim_frames:
            lod_blob += struct.pack("<fffffff", af.tx, af.ty, af.tz, af.rx, af.ry, af.rz, af.frame)

        quantized_meshes.append(
            CffMesh(
                name=m.name,
                tex_index=m.tex_index,
                vertices=q_verts,
                faces=m.faces,
                anim_frames=m.anim_frames,
                origin=(mx, my, mz),
                radius=rad,
                unknown_flag=m.unknown_flag,
            )
        )

    pre_bsp_len = 44 + len(tex_blob) + len(mat_blob) + len(lod_blob)
    if model.raw_bsp is not None:
        bsp_blob = model.raw_bsp
        bsp_off = pre_bsp_len
    elif model.build_bsp:
        bsp_blob = build_bsp_section(quantized_meshes)
        bsp_off = pre_bsp_len if bsp_blob else 0
    else:
        bsp_blob = b""
        bsp_off = 0

    model_radius = model.lod_dist if model.lod_dist > 0.0 else math.sqrt(sx * sx + sy * sy + sz * sz) * 1.35
    header = struct.pack(
        "<ffffffIIIIf",
        ox,
        oy,
        oz,
        sx,
        sy,
        sz,
        len(model.textures),
        nmat,
        1,
        bsp_off,
        model_radius,
    )

    full = header + tex_blob + mat_blob + lod_blob + bsp_blob
    with open(path, "wb") as f:
        f.write(full)

    return {
        "bytes": len(full),
        "meshes": len(model.meshes),
        "verts": sum(len(m.vertices) for m in model.meshes),
        "faces": sum(len(m.faces) for m in model.meshes),
        "bsp_off": bsp_off,
        "bsp_bytes": len(bsp_blob),
    }


def merge_meshes_by_texture(
    raw_tris_by_tex: dict[str, list[tuple[tuple, tuple, tuple]]],
    max_verts_per_mesh: int = 8000,
    unknown_flag: int = 0,
) -> tuple[list[str], list[CffMesh]]:
    """Упаковывает словарь {tex_name: [(v0, v1, v2), ...]} в оптимальные CffMesh."""
    textures = sorted(raw_tris_by_tex.keys())
    meshes: list[CffMesh] = []
    for ti, tname in enumerate(textures):
        tris = raw_tris_by_tex[tname]
        if not tris:
            continue
        cur_verts: list[tuple] = []
        cur_vmap: dict[tuple, int] = {}
        cur_faces: list[tuple[int, int, int]] = []

        def flush():
            if cur_faces:
                meshes.append(
                    CffMesh(
                        name=f"m{len(meshes):03d}"[:4],
                        tex_index=ti,
                        vertices=list(cur_verts),
                        faces=list(cur_faces),
                        unknown_flag=unknown_flag,
                    )
                )
            cur_verts.clear()
            cur_vmap.clear()
            cur_faces.clear()

        for v0, v1, v2 in tris:
            if len(cur_verts) + 3 > max_verts_per_mesh:
                flush()
            idxs = []
            for v in (v0, v1, v2):
                # Дедупликация вершин с округлением
                key = (
                    round(v[0], 4),
                    round(v[1], 4),
                    round(v[2], 4),
                    round(v[3], 4),
                    round(v[4], 4),
                    int(v[5]),
                    int(v[6]),
                    int(v[7]),
                )
                vi = cur_vmap.get(key)
                if vi is None:
                    vi = len(cur_verts)
                    cur_vmap[key] = vi
                    cur_verts.append(v)
                idxs.append(vi)
            cur_faces.append((idxs[0], idxs[1], idxs[2]))
        flush()

    return textures, meshes
