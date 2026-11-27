"""纯标准库 QR Code 生成器（byte mode / 纠错级别 M / 版本 1-10）。

只用于生成 TOTP 验证二维码，不引入任何第三方依赖。
实现参考 ISO/IEC 18004：数据编码 → Reed-Solomon 纠错 → 矩阵布局 → 掩码 → SVG。
"""
from __future__ import annotations

from typing import List

# ---------- GF(256) 伽罗华域 ----------
_EXP = [0] * 512
_LOG = [0] * 256
_x = 1
for _i in range(255):
    _EXP[_i] = _x
    _LOG[_x] = _i
    _x <<= 1
    if _x & 0x100:
        _x ^= 0x11D
for _i in range(255, 512):
    _EXP[_i] = _EXP[_i - 255]


def _mul(a: int, b: int) -> int:
    if a == 0 or b == 0:
        return 0
    return _EXP[_LOG[a] + _LOG[b]]


def _rs_generator(degree: int) -> List[int]:
    g = [1]
    for i in range(degree):
        root = _EXP[i]
        out = [0] * (len(g) + 1)
        for j, c in enumerate(g):
            out[j] ^= c
            out[j + 1] ^= _mul(c, root)
        g = out
    return g


def _rs_remainder(data: List[int], ec_len: int) -> List[int]:
    gen = _rs_generator(ec_len)
    rem = [0] * ec_len
    for b in data:
        factor = b ^ rem[0]
        rem = rem[1:] + [0]
        for i in range(ec_len):
            rem[i] ^= _mul(gen[i + 1], factor)
    return rem


# ---------- 容量表（纠错级别 M） ----------
_ECC_PER_BLOCK = [-1, 10, 16, 26, 18, 24, 16, 18, 22, 22, 26]
_NUM_BLOCKS = [-1, 1, 1, 1, 2, 2, 4, 4, 4, 5, 5]


def _raw_modules(ver: int) -> int:
    result = (16 * ver + 128) * ver + 64
    if ver >= 2:
        numalign = ver // 7 + 2
        result -= (25 * numalign - 10) * numalign - 55
        if ver >= 7:
            result -= 36
    return result


def _choose_version(byte_len: int) -> int:
    for ver in range(1, 11):
        cci_bits = 8 if ver < 10 else 16
        needed = 4 + cci_bits + byte_len * 8
        data_capacity = (_raw_modules(ver) // 8
                         - _ECC_PER_BLOCK[ver] * _NUM_BLOCKS[ver]) * 8
        if needed <= data_capacity:
            return ver
    raise ValueError("内容过长，无法编码为二维码")


def _align_positions(ver: int) -> List[int]:
    if ver == 1:
        return []
    num = ver // 7 + 2
    step = 26 if ver == 32 else ((ver * 4 + num * 2 + 1) // (num * 2 - 2)) * 2
    result = [6]
    pos = ver * 4 + 10
    tail = []
    for _ in range(num - 1):
        tail.append(pos)
        pos -= step
    return result + list(reversed(tail))


def _bit(value: int, i: int) -> bool:
    return ((value >> i) & 1) != 0


def _encode_data(text: str, ver: int) -> List[int]:
    data = text.encode("utf-8")
    cci_bits = 8 if ver < 10 else 16
    bits: List[int] = []

    def append(value: int, length: int) -> None:
        for i in range(length - 1, -1, -1):
            bits.append((value >> i) & 1)

    append(0b0100, 4)          # byte mode
    append(len(data), cci_bits)
    for b in data:
        append(b, 8)

    capacity = (_raw_modules(ver) // 8
                - _ECC_PER_BLOCK[ver] * _NUM_BLOCKS[ver]) * 8
    append(0, min(4, capacity - len(bits)))
    while len(bits) % 8:
        bits.append(0)
    codewords = [int("".join(map(str, bits[i:i + 8])), 2)
                 for i in range(0, len(bits), 8)]
    for pad in (0xEC, 0x11):
        while len(codewords) * 8 < capacity:
            codewords.append(pad)
    return codewords


def _add_ecc(codewords: List[int], ver: int) -> List[int]:
    ecc_len = _ECC_PER_BLOCK[ver]
    num_blocks = _NUM_BLOCKS[ver]
    raw = _raw_modules(ver) // 8
    short_len = raw // num_blocks
    num_short = num_blocks - raw % num_blocks
    short_data_len = short_len - ecc_len

    blocks: List[List[int]] = []
    pos = 0
    for i in range(num_blocks):
        length = short_data_len if i < num_short else short_data_len + 1
        blocks.append(codewords[pos:pos + length])
        pos += length

    ec_blocks = [_rs_remainder(b, ecc_len) for b in blocks]
    out: List[int] = []
    for i in range(short_data_len + 1):
        for b in blocks:
            if i < len(b):
                out.append(b[i])
    for i in range(ecc_len):
        for eb in ec_blocks:
            out.append(eb[i])
    return out


def _mask_bit(mask: int, i: int, j: int) -> bool:
    if mask == 0:
        return (i + j) % 2 == 0
    if mask == 1:
        return i % 2 == 0
    if mask == 2:
        return j % 3 == 0
    if mask == 3:
        return (i + j) % 3 == 0
    if mask == 4:
        return (i // 2 + j // 3) % 2 == 0
    if mask == 5:
        return (i * j) % 2 + (i * j) % 3 == 0
    if mask == 6:
        return ((i * j) % 2 + (i * j) % 3) % 2 == 0
    return ((i + j) % 2 + (i * j) % 3) % 2 == 0


def _penalty(modules: List[List[bool]]) -> int:
    size = len(modules)
    result = 0
    # 规则 1 + 3：行/列连续同色与 1:1:3:1:1 模式
    for line in modules + [list(col) for col in zip(*modules)]:
        run_color = line[0]
        run_len = 0
        for cell in line:
            if cell == run_color:
                run_len += 1
            else:
                if run_len >= 5:
                    result += 3 + run_len - 5
                if run_len == 5 and not any(line[max(0, i - 4):i + 4] ==
                                            [False, True, True, True, False, True, False, True]
                                            for i in range(len(line))):
                    pass
                run_color = cell
                run_len = 1
        if run_len >= 5:
            result += 3 + run_len - 5
        # 1:1:3:1:1 模式（含 4 个浅色边界变体）
        seq = [False, True, True, True, False, True, False] + [False] * 4
        seq2 = [False] * 4 + [False, True, True, True, False, True, False]
        for i in range(len(line) - 10):
            window = line[i:i + 11]
            if window == seq or window == seq2:
                result += 40
    # 规则 2：2x2 同色块
    for i in range(size - 1):
        for j in range(size - 1):
            c = modules[i][j]
            if c == modules[i][j + 1] == modules[i + 1][j] == modules[i + 1][j + 1]:
                result += 3
    # 规则 4：深色比例偏离 50%
    dark = sum(sum(row) for row in modules)
    total = size * size
    result += (abs(dark * 20 - total * 10) // total) * 10
    return result


def _format_bits(mask: int) -> int:
    # 纠错级别 M 的格式位为 00
    data = mask  # (00 << 3) | mask
    rem = data
    for _ in range(10):
        rem = (rem << 1) ^ ((rem >> 9) * 0x537)
    return ((data << 10) | rem) ^ 0x5412


def _draw_function_patterns(modules: List[List[bool]], is_func: List[List[bool]],
                            ver: int) -> None:
    size = len(modules)

    def set_fn(x: int, y: int, dark: bool) -> None:
        if 0 <= x < size and 0 <= y < size:
            modules[y][x] = dark
            is_func[y][x] = True

    # 定位图案 + 分隔符
    for cx, cy in ((3, 3), (size - 4, 3), (3, size - 4)):
        for dy in range(-4, 5):
            for dx in range(-4, 5):
                x, y = cx + dx, cy + dy
                dist = max(abs(dx), abs(dy))
                set_fn(x, y, dist != 2 and dist != 4)

    # 对齐图案
    positions = _align_positions(ver)
    count = len(positions)
    for i in range(count):
        for j in range(count):
            if (i == 0 and j == 0) or (i == 0 and j == count - 1) or (i == count - 1 and j == 0):
                continue
            cx, cy = positions[j], positions[i]
            for dy in range(-2, 3):
                for dx in range(-2, 3):
                    set_fn(cx + dx, cy + dy, max(abs(dx), abs(dy)) != 1)

    # 定时图案
    for i in range(size):
        if not is_func[6][i]:
            set_fn(i, 6, i % 2 == 0)
        if not is_func[i][6]:
            set_fn(6, i, i % 2 == 0)

    # 格式信息区域占位
    for i in range(9):
        set_fn(8, i, False)
        set_fn(i, 8, False)
    for i in range(8):
        set_fn(size - 1 - i, 8, False)
        set_fn(8, size - 1 - i, False)
    set_fn(8, size - 8, True)  # 固定深色模块

    # 版本信息区域占位（版本 >= 7）
    if ver >= 7:
        for i in range(18):
            a = size - 11 + i % 3
            b = i // 3
            set_fn(a, b, False)
            set_fn(b, a, False)


def _place_format_version(modules: List[List[bool]], ver: int, mask: int) -> None:
    size = len(modules)
    bits = _format_bits(mask)

    for i in range(6):
        modules[i][8] = _bit(bits, i)
    modules[7][8] = _bit(bits, 6)
    modules[8][8] = _bit(bits, 7)
    modules[8][7] = _bit(bits, 8)
    for i in range(9, 15):
        modules[8][14 - i] = _bit(bits, i)
    for i in range(8):
        modules[8][size - 1 - i] = _bit(bits, i)
    for i in range(8, 15):
        modules[size - 15 + i][8] = _bit(bits, i)

    if ver >= 7:
        rem = ver
        for _ in range(12):
            rem = (rem << 1) ^ ((rem >> 11) * 0x1F25)
        vbits = (ver << 12) | rem
        for i in range(18):
            bit = _bit(vbits, i)
            a = size - 11 + i % 3
            b = i // 3
            modules[b][a] = bit
            modules[a][b] = bit


def encode(text: str) -> List[List[bool]]:
    """生成二维码矩阵（布尔二维列表，True 为深色模块）。"""
    ver = _choose_version(len(text.encode("utf-8")))
    size = ver * 4 + 17
    codewords = _add_ecc(_encode_data(text, ver), ver)

    modules = [[False] * size for _ in range(size)]
    is_func = [[False] * size for _ in range(size)]
    _draw_function_patterns(modules, is_func, ver)

    #  zigzag 放置数据位
    bit_pos = 0
    right = size - 1
    while right >= 1:
        if right == 6:
            right = 5
        for vert in range(size):
            for j in range(2):
                x = right - j
                upward = ((right + 1) & 2) == 0
                y = size - 1 - vert if upward else vert
                if not is_func[y][x] and bit_pos < len(codewords) * 8:
                    modules[y][x] = _bit(codewords[bit_pos >> 3], 7 - (bit_pos & 7))
                    bit_pos += 1
        right -= 2

    # 选择惩罚最低的掩码
    best_mask = 0
    best_penalty = None
    for mask in range(8):
        candidate = [row[:] for row in modules]
        for i in range(size):
            for j in range(size):
                if not is_func[i][j] and _mask_bit(mask, i, j):
                    candidate[i][j] = not candidate[i][j]
        _place_format_version(candidate, ver, mask)
        score = _penalty(candidate)
        if best_penalty is None or score < best_penalty:
            best_penalty = score
            best_mask = mask

    for i in range(size):
        for j in range(size):
            if not is_func[i][j] and _mask_bit(best_mask, i, j):
                modules[i][j] = not modules[i][j]
    _place_format_version(modules, ver, best_mask)
    return modules


def to_svg(text: str, box_size: int = 5, border: int = 4) -> str:
    """生成可直接内嵌的 SVG 字符串。"""
    modules = encode(text)
    size = len(modules)
    dim = (size + border * 2) * box_size
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{dim}" height="{dim}" '
             f'viewBox="0 0 {dim} {dim}" shape-rendering="crispEdges" role="img">',
             f'<rect width="{dim}" height="{dim}" fill="#ffffff"/>']
    for i, row in enumerate(modules):
        for j, dark in enumerate(row):
            if dark:
                x = (j + border) * box_size
                y = (i + border) * box_size
                parts.append(f'<rect x="{x}" y="{y}" width="{box_size}" height="{box_size}" fill="#000000"/>')
    parts.append('</svg>')
    return "".join(parts)
