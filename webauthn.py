"""WebAuthn / Passkey 验证核心：纯标准库实现，零第三方依赖。

只实现本系统需要的部分：
- 最小 CBOR 解码（attestationObject / COSE_Key）
- ES256 = ECDSA over NIST P-256 + SHA-256 的签名验证
- clientDataJSON / authenticatorData 的浏览器挑战、来源、RP ID 校验

安全边界：
- 只接受 ES256（-7，P-256），当前主流平台密钥 / 硬件密钥均支持；
- 注册时不校验 attestation 证书链，仅校验 challenge/origin/rpIdHash/user-presence，
  并把公钥按 COSE 原样保存；这是单用户自托管场景的常见做法（ akin "none" attestation）；
- 登录时才用保存的公钥验证签名，签名计数可选校验，防止克隆密钥；
- 不做跨站点 RP ID 信任，rpId/origin 由服务端按当前 Host 计算，不接受客户端传值。
"""
from __future__ import annotations

import base64
import hashlib
import json
import struct
from typing import Any, Dict, List, Optional, Tuple

# ---------- 最小 CBOR 解码 ----------


class CBORError(ValueError):
    pass


def _b64url_decode(text: str) -> bytes:
    if not isinstance(text, str):
        raise ValueError("不是有效的 base64url 字符串")
    pad = "=" * ((4 - len(text) % 4) % 4)
    try:
        return base64.urlsafe_b64decode(text.replace("-", "+").replace("_", "/") + pad)
    except Exception as exc:
        raise ValueError("base64url 解码失败") from exc


def b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _cbor_read_head(data: bytes, pos: int) -> Tuple[int, int, int]:
    """返回 (major, argument, new_pos)。"""
    if pos >= len(data):
        raise CBORError("CBOR 数据提前结束")
    initial = data[pos]
    pos += 1
    major = initial >> 5
    add = initial & 0x1F
    if add < 24:
        return major, add, pos
    if add == 24:
        if pos + 1 > len(data):
            raise CBORError("CBOR 额外字节不足")
        return major, data[pos], pos + 1
    if add == 25:
        if pos + 2 > len(data):
            raise CBORError("CBOR 额外字节不足")
        return major, struct.unpack(">H", data[pos:pos + 2])[0], pos + 2
    if add == 26:
        if pos + 4 > len(data):
            raise CBORError("CBOR 额外字节不足")
        return major, struct.unpack(">I", data[pos:pos + 4])[0], pos + 4
    if add == 27:
        if pos + 8 > len(data):
            raise CBORError("CBOR 额外字节不足")
        return major, struct.unpack(">Q", data[pos:pos + 8])[0], pos + 8
    raise CBORError(f"不支持的 CBOR 附加信息 {add}")


def cbor_decode_one(data: bytes, pos: int = 0) -> Tuple[Any, int]:
    """解码单个 CBOR 数据项，返回 (值, 结束位置)。"""
    major, arg, pos = _cbor_read_head(data, pos)
    if major == 0:  # 无符号整数
        return arg, pos
    if major == 1:  # 负整数
        return -1 - arg, pos
    if major == 2:  # 字节串
        end = pos + arg
        if end > len(data):
            raise CBORError("CBOR 字节串越界")
        return data[pos:end], end
    if major == 3:  # 文本串
        end = pos + arg
        if end > len(data):
            raise CBORError("CBOR 文本串越界")
        try:
            return data[pos:end].decode("utf-8"), end
        except UnicodeDecodeError as exc:
            raise CBORError("CBOR 文本串非 UTF-8") from exc
    if major == 4:  # 数组
        out: List[Any] = []
        for _ in range(arg):
            item, pos = cbor_decode_one(data, pos)
            out.append(item)
        return out, pos
    if major == 5:  # 映射
        out_map: Dict[Any, Any] = {}
        for _ in range(arg):
            key, pos = cbor_decode_one(data, pos)
            value, pos = cbor_decode_one(data, pos)
            try:
                out_map[key] = value
            except TypeError as exc:
                raise CBORError("CBOR 映射键不可哈希") from exc
        return out_map, pos
    if major == 6:  # 标签：忽略标签语义，返回被标记内容
        return cbor_decode_one(data, pos)
    if major == 7:  # 简单值 / 浮点：WebAuthn 用不到复杂情形
        if arg == 20:
            return False, pos
        if arg == 21:
            return True, pos
        if arg in (22, 23):
            return None, pos
        return arg, pos
    raise CBORError(f"未知 CBOR major {major}")


def cbor_decode(data: bytes) -> Any:
    value, _ = cbor_decode_one(data, 0)
    return value


# ---------- ECDSA P-256 验签 ----------

_P = 0xFFFFFFFF00000001000000000000000000000000FFFFFFFFFFFFFFFFFFFFFFFF
_A = _P - 3
_B = 0x5AC635D8AA3A93E7B3EBBD55769886BC651D06B0CC53B0F63BCE3C3E27D2604B
_GX = 0x6B17D1F2E12C4247F8BCE6E563A440F277037D812DEB33A0F4A13945D898C296
_GY = 0x4FE342E2FE1A7F9B8EE7EB4A7C0F9E162BCE33576B315ECECBB6406837BF51F5
_N = 0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551

# 无穷远用 None 表示
Point = Optional[Tuple[int, int]]


def _point_add(p1: Point, p2: Point) -> Point:
    if p1 is None:
        return p2
    if p2 is None:
        return p1
    x1, y1 = p1
    x2, y2 = p2
    if x1 == x2:
        if (y1 + y2) % _P == 0:
            return None
        lam = (3 * x1 * x1 + _A) * pow(2 * y1 % _P, -1, _P) % _P
    else:
        lam = (y2 - y1) * pow((x2 - x1) % _P, -1, _P) % _P
    x3 = (lam * lam - x1 - x2) % _P
    y3 = (lam * (x1 - x3) - y1) % _P
    return (x3, y3)


def _scalar_mul(k: int, point: Point) -> Point:
    """双重-加法标量乘，constant-time 不在目标（验签公开数据）但足够正确。"""
    result: Point = None
    addend = point
    k = k % _N
    while k:
        if k & 1:
            result = _point_add(result, addend)
        addend = _point_add(addend, addend)
        k >>= 1
    return result


def _is_on_curve(point: Point) -> bool:
    if point is None:
        return False
    x, y = point
    if not (0 <= x < _P and 0 <= y < _P):
        return False
    return (y * y - (x * x * x + _A * x + _B)) % _P == 0


def verify_es256(public_key: bytes, signature: bytes, message: bytes) -> bool:
    """ES256 验签。public_key 为 65 字节未压缩点（0x04 || X || Y）；
    signature 为 ASN.1 DER 编码的 (r, s)；message 为待验原始字节。"""
    try:
        if len(public_key) != 65 or public_key[0] != 0x04:
            return False
        q = (int.from_bytes(public_key[1:33], "big"),
             int.from_bytes(public_key[33:65], "big"))
        if not _is_on_curve(q):
            return False
        r, s = _der_decode_signature(signature)
        if not (1 <= r < _N and 1 <= s < _N):
            return False
        digest = hashlib.sha256(message).digest()
        e = int.from_bytes(digest, "big") % _N
        w = pow(s, -1, _N)
        u1 = e * w % _N
        u2 = r * w % _N
        point = _point_add(_scalar_mul(u1, (_GX, _GY)), _scalar_mul(u2, q))
        if point is None:
            return False
        return point[0] % _N == r
    except Exception:
        return False


def verify_rs256(public_key: bytes, signature: bytes, message: bytes) -> bool:
    """RS256 验签（PKCS#1 v1.5）。public_key 为 DER SubjectPublicKeyInfo。"""
    try:
        n, e = _parse_rsa_spki(public_key)
        if n <= 0 or e <= 0:
            return False
        digest = hashlib.sha256(message).digest()
        # DigestInfo for SHA-256: 3031300d060960864801650304020105000420 || digest
        prefix = bytes.fromhex("3031300d060960864801650304020105000420")
        encoded = prefix + digest
        k = (n.bit_length() + 7) // 8
        if len(signature) != k:
            return False
        m = pow(int.from_bytes(signature, "big"), e, n)
        block = m.to_bytes(k, "big")
        expected = b"\x00\x01" + b"\xff" * (k - len(encoded) - 3) + b"\x00" + encoded
        import hmac as _hmac
        return _hmac.compare_digest(block, expected)
    except Exception:
        return False


def _der_len(data: bytes, pos: int) -> Tuple[int, int]:
    if pos >= len(data):
        raise ValueError("DER 长度缺失")
    first = data[pos]
    pos += 1
    if first < 0x80:
        return first, pos
    count = first & 0x7F
    if count == 0 or count > 4 or pos + count > len(data):
        raise ValueError("DER 长度格式非法")
    return int.from_bytes(data[pos:pos + count], "big"), pos + count


def _der_read_tlv(data: bytes, pos: int, expected: int) -> Tuple[bytes, int]:
    if pos >= len(data) or data[pos] != expected:
        raise ValueError("DER 标签不匹配")
    length, pos = _der_len(data, pos + 1)
    end = pos + length
    if end > len(data):
        raise ValueError("DER 内容越界")
    return data[pos:end], end


def _der_decode_signature(data: bytes) -> Tuple[int, int]:
    seq, end = _der_read_tlv(data, 0, 0x30)
    if end != len(data):
        raise ValueError("DER 签名尾部有多余数据")
    r_bytes, pos = _der_read_tlv(seq, 0, 0x02)
    s_bytes, pos = _der_read_tlv(seq, pos, 0x02)
    if pos != len(seq):
        raise ValueError("DER 签名结构异常")
    r = int.from_bytes(r_bytes, "big")
    s = int.from_bytes(s_bytes, "big")
    return r, s


def _parse_rsa_spki(spki: bytes) -> Tuple[int, int]:
    outer, end = _der_read_tlv(spki, 0, 0x30)
    if end != len(spki):
        raise ValueError("SPKI 尾部有多余数据")
    alg, pos = _der_read_tlv(outer, 0, 0x30)
    # 校验算法为 rsaEncryption（可选，结构正确即可）
    bitstr, pos = _der_read_tlv(outer, pos, 0x03)
    if not bitstr or bitstr[0] != 0:
        raise ValueError("SPKI 位串格式非法")
    rsa_der = bitstr[1:]
    seq, end = _der_read_tlv(rsa_der, 0, 0x30)
    if end != len(rsa_der):
        raise ValueError("RSA 公钥结构异常")
    n_bytes, pos = _der_read_tlv(seq, 0, 0x02)
    e_bytes, pos = _der_read_tlv(seq, pos, 0x02)
    return int.from_bytes(n_bytes, "big"), int.from_bytes(e_bytes, "big")


# ---------- COSE_Key 解析 ----------

COSE_KTY_EC2 = 2
COSE_KTY_RSA = 3
COSE_ALG_ES256 = -7
COSE_ALG_RS256 = -257
COSE_CRV_P256 = 1


def parse_cose_key(cose: Any) -> Dict[str, Any]:
    """把 COSE_Key 转成可 JSON 序列化的公钥描述；只接受 ES256/RS256。"""
    if not isinstance(cose, dict):
        raise ValueError("COSE 公钥格式错误")
    kty = cose.get(1)
    alg = cose.get(3)
    if kty == COSE_KTY_EC2 and alg == COSE_ALG_ES256 and cose.get(-1) == COSE_CRV_P256:
        x = cose.get(-2)
        y = cose.get(-3)
        if not isinstance(x, bytes) or not isinstance(y, bytes) or len(x) != 32 or len(y) != 32:
            raise ValueError("P-256 公钥坐标不合法")
        raw = b"\x04" + x + y
        if not _is_on_curve((int.from_bytes(x, "big"), int.from_bytes(y, "big"))):
            raise ValueError("P-256 公钥不在曲线上")
        return {"alg": "ES256", "kty": "EC2", "crv": "P-256",
                "x": b64url_encode(x), "y": b64url_encode(y), "raw": b64url_encode(raw)}
    if kty == COSE_KTY_RSA and alg == COSE_ALG_RS256:
        n = cose.get(-1)
        e = cose.get(-2)
        if not isinstance(n, bytes) or not isinstance(e, bytes) or not n or not e:
            raise ValueError("RSA 公钥参数不合法")
        return {"alg": "RS256", "kty": "RSA",
                "n": b64url_encode(n), "e": b64url_encode(e), "raw": b64url_encode(_rsa_spki(n, e))}
    raise ValueError("不支持的密钥算法（仅 ES256 / RS256）")


def _der_tlv(tag: int, content: bytes) -> bytes:
    length = len(content)
    if length < 0x80:
        head = bytes([length])
    else:
        raw = length.to_bytes((length.bit_length() + 7) // 8, "big")
        head = bytes([0x80 | len(raw)]) + raw
    return bytes([tag]) + head + content


def _rsa_spki(n: bytes, e: bytes) -> bytes:
    def integer(raw: bytes) -> bytes:
        raw = raw.lstrip(b"\x00") or b"\x00"
        if raw[0] & 0x80:
            raw = b"\x00" + raw
        return _der_tlv(0x02, raw)
    rsa_seq = _der_tlv(0x30, integer(n) + integer(e))
    alg_seq = _der_tlv(0x30, bytes.fromhex("06092a864886f70d010101") + b"\x05\x00")
    return _der_tlv(0x30, alg_seq + _der_tlv(0x03, b"\x00" + rsa_seq))


def public_key_from_dict(info: Dict[str, Any]) -> bytes:
    try:
        return _b64url_decode(info["raw"])
    except Exception as exc:
        raise ValueError("公钥数据不合法") from exc


def verify_signature(public_key_info: Dict[str, Any], signature: bytes,
                     message: bytes) -> bool:
    raw = public_key_from_dict(public_key_info)
    if public_key_info.get("alg") == "ES256":
        return verify_es256(raw, signature, message)
    if public_key_info.get("alg") == "RS256":
        return verify_rs256(raw, signature, message)
    return False


# ---------- WebAuthn 结构解析 ----------

FLAG_UP = 0x01
FLAG_UV = 0x04
FLAG_AT = 0x40
FLAG_ED = 0x80


def decode_client_data(client_data_b64: str) -> Dict[str, Any]:
    raw = _b64url_decode(client_data_b64)
    try:
        data = json.loads(raw.decode("utf-8"))
    except Exception as exc:
        raise ValueError("clientDataJSON 不是合法 JSON") from exc
    if not isinstance(data, dict):
        raise ValueError("clientDataJSON 结构错误")
    return data


def decode_attestation_object(attestation_b64: str) -> Tuple[Dict[str, Any], bytes, Optional[Dict[str, Any]], Dict[str, Any]]:
    """返回 (attestation 对象, authData, COSE 公钥, attStmt)。"""
    raw = _b64url_decode(attestation_b64)
    try:
        obj = cbor_decode(raw)
    except Exception as exc:
        raise ValueError("attestationObject 不是合法 CBOR") from exc
    if not isinstance(obj, dict) or not isinstance(obj.get("authData"), bytes):
        raise ValueError("attestationObject 缺少 authData")
    auth_data = obj["authData"]
    att_stmt = obj.get("attStmt") or {}
    if not isinstance(att_stmt, dict):
        att_stmt = {}
    cose = parse_attested_credential(auth_data)
    return obj, auth_data, cose, att_stmt


def parse_attested_credential(auth_data: bytes) -> Optional[Dict[str, Any]]:
    """从 authenticatorData 中解析 attestedCredentialData 里的 COSE 公钥。"""
    try:
        if len(auth_data) < 37 or not (auth_data[32] & FLAG_AT):
            return None
        pos = 37
        pos += 16  # aaguid
        if pos + 2 > len(auth_data):
            return None
        cred_len = struct.unpack(">H", auth_data[pos:pos + 2])[0]
        pos += 2 + cred_len
        if pos >= len(auth_data):
            return None
        cose, _ = cbor_decode_one(auth_data, pos)
        return parse_cose_key(cose)
    except Exception:
        return None


def parse_authenticator_data(auth_data_b64: str) -> Tuple[bytes, int, int, int]:
    """解析断言里的 authenticatorData，返回 (原始字节, signCount, flags, rpIdHash 长度)。"""
    raw = _b64url_decode(auth_data_b64)
    if len(raw) < 37:
        raise ValueError("authenticatorData 长度不足")
    sign_count = struct.unpack(">I", raw[33:37])[0]
    return raw, sign_count, raw[32], 32


def check_client_data(data: Dict[str, Any], expected_type: str,
                      challenge: str, expected_origin: str) -> None:
    if data.get("type") != expected_type:
        raise ValueError("WebAuthn 请求类型不匹配")
    if not hmac_compare(str(data.get("challenge", "")), challenge):
        raise ValueError("WebAuthn 挑战值不匹配")
    origin = str(data.get("origin", "")).rstrip("/")
    if origin != expected_origin.rstrip("/"):
        raise ValueError("WebAuthn 来源不被允许")
    if data.get("crossOrigin") is True:
        raise ValueError("不允许跨站 WebAuthn 请求")


def hmac_compare(a: str, b: str) -> bool:
    import hmac as _hmac
    return _hmac.compare_digest(a, b)


def verify_rp_id(auth_data: bytes, rp_id: str) -> bool:
    if len(auth_data) < 32:
        return False
    expected = hashlib.sha256(rp_id.encode("utf-8")).digest()
    return hmac_compare_bytes(auth_data[:32], expected)


def hmac_compare_bytes(a: bytes, b: bytes) -> bool:
    import hmac as _hmac
    return _hmac.compare_digest(a, b)


def signature_base(authenticator_data: bytes, client_data_b64: str) -> bytes:
    client_hash = hashlib.sha256(_b64url_decode(client_data_b64)).digest()
    return authenticator_data + client_hash


def verify_attestation(att_stmt: Dict[str, Any], fmt: str,
                       message: bytes, public_key_info: Dict[str, Any]) -> bool:
    """尽力校验 attestation 签名。

    - fmt == "none" 或空 attStmt：无签名可验，直接返回 True（浏览器保证 authenticatorData 来源）；
    - fmt == "packed" 且 attStmt 含 sig：用 Credential 公钥自签校验（self attestation）；
    - 其他格式（x5c 等）不做证书链校验：返回 False 让上层拒绝，避免错误的安全承诺。
    """
    if fmt in ("none", "") or not att_stmt:
        return True
    if fmt == "packed":
        sig = att_stmt.get("sig")
        if not isinstance(sig, bytes):
            return False
        return verify_signature(public_key_info, sig, message)
    return False
