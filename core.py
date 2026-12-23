#════════════════════════════

import asyncio
import random
import uuid
import time
import json
import sys
from datetime import datetime

import httpx
from google_play_scraper import app as play_scraper
from protobuf_decoder.protobuf_decoder import Parser
from Crypto.Cipher import AES
from Crypto.Util.Padding import pad

from Pb2 import SAMI_LoginResponse, SAMI_PortSchema


# ═══════════════════════════════════════════════════════════════
#              ★ প্রিমিয়াম কনসোল ডিজাইন ইউটিল (SAMI YT) ★
# ═══════════════════════════════════════════════════════════════

def _c(text, color):
    """সহজ রঙিন টেক্সট হেল্পার"""
    colors = {
        "cyan":    "\033[1;36m",
        "green":   "\033[1;32m",
        "yellow":  "\033[1;33m",
        "red":     "\033[1;31m",
        "magenta": "\033[1;35m",
        "white":   "\033[1;37m",
        "gray":    "\033[1;90m",
        "reset":   "\033[0m",
    }
    return f"{colors.get(color, '')}{text}{colors['reset']}"


def log(level, msg):
    """টাইমস্ট্যাম্প ও আইকনসহ প্রিমিয়াম লগ"""
    icons = {
        "INFO":  ("cyan",    "ℹ"),
        "OK":    ("green",   "✔"),
        "WAIT":  ("yellow",  "⏳"),
        "WARN":  ("yellow",  "⚠"),
        "ERROR": ("red",     "✘"),
        "BOT":   ("magenta", "★"),
        "NET":   ("cyan",    "⇄"),
    }
    color, icon = icons.get(level, ("white", "•"))
    ts = time.strftime("%H:%M:%S")
    print(f"{_c(f'[{ts}]', 'gray')} {_c(f'{icon} {level:<5}', color)} │ {msg}")


def print_banner():
    """লগইন ইঞ্জিনের প্রিমিয়াম ব্যানার"""
    print("\n" + "═" * 68)
    print(_c("      ★  R A F I N  T x T  —  P R E M I U M   L O G I N  ★", "magenta"))
    print(_c("             Free Fire OB56 Guest Login Engine", "cyan"))
    print("═" * 68 + "\n")


def print_box(title, pairs):
    """সুন্দর বক্সে কী-ভ্যালু দেখাবে"""
    width = 60
    print(_c(f"┌{'─' * width}┐", "magenta"))
    print(_c("│", "magenta") + _c(f" {title.center(width - 2)} ", "yellow") + _c("│", "magenta"))
    print(_c(f"├{'─' * width}┤", "magenta"))
    for k, v in pairs:
        line = f"  {_c(f'{k:<16}', 'cyan')}: {_c(str(v), 'green')}"
        pad_len = width - 4 - len(k) - len(str(v))
        print(_c("│", "magenta") + f" {line}{' ' * max(pad_len, 0)}" + _c("│", "magenta"))
    print(_c(f"└{'─' * width}┘", "magenta") + "\n")


# ═══════════════════════════════════════════════════════════════
#              ★ কনস্ট্যান্ট (SAMI YT এডিশন) ★
# ═══════════════════════════════════════════════════════════════

# ═══════════════════════════════════════════════════════════════
# SAMI_Login.py — SAMI লগইন ইঞ্জিন (OB56 ফিক্সড)
# ═══════════════════════════════════════════════════════════════

import asyncio, random, uuid, time, json
import httpx
from datetime import datetime
from protobuf_decoder.protobuf_decoder import Parser
from Crypto.Cipher import AES
from Crypto.Util.Padding import pad, unpad

# ═══════════════════════════════════════════════════════════════
# SAMI — গ্লোবাল কী ও সেটিংস
# ═══════════════════════════════════════════════════════════════

AES_KEY = b'4>!?DMF*4U+:T$.4'
AES_IV  = b'tru1*eN!tIC.b}j~'

REGION_LANG = {
    "BD": "bn", "IND": "hi", "PK": "ur", "SG": "en", "ID": "id",
    "ME": "ar", "VN": "vi", "TW": "zh", "CIS": "ru", "TH": "th",
    "EU": "en", "US": "en", "SAC": "es", "LK": "en", "BR": "pt",
}

DEFAULT_HEADERS = {
    'User-Agent': 'UnityPlayer/2018.4.12f1 (UnityWebRequest/1.0, libcurl/8.5.0-DEV)',
    'Connection': 'Keep-Alive',
    'Accept-Encoding': 'gzip',
    'Content-Type': 'application/x-www-form-urlencoded',
    'Expect': '100-continue',
    'X-Unity-Version': '2018.4.12f1',
    'X-GA': 'v1 1',
    'ReleaseVersion': 'OB56',
}

FIELD_108_HEX = (
    "474752450101010071020000b71a36d81e6c85948ec6d11e28c3c95d2cc7b43d33face8e41"
    "6473efe9adb8801e96e4c9a4f6bb2ade2e535afca479cad8d5eb3847b4bbf6b43dde8389"
    "00f3e34874c12603ffbe82b5c8a542aad4900986c4a9c87c8d5beeedacc3ff8ec5a8ea69"
    "a255ef8b4b960acf83bb15750798d9ea59f601bf0a13e7f2724ce926ad3b5db819978e56"
    "e12b2fa8a0966828fe242c62417e287fbe4501148b064a25e47fcb34566f656a732d3290"
    "80a35ff3cf4428699b4d7deaccd2b65a1291fea201e7f14a97ec298c424e45c6655d39f7"
    "8de51bc0b8e62c771bb604ebcab4223536a87c08d368fe8c9a3fb3f3a6f41724a0935ca0"
    "c9a1205be59444197cc269a7a440aa11978a3b0b7cab25795350e721386938c0d9e63b83"
    "0db73a77be5df80a2c9cb4f2f6efac24d86f4c404df729cf985e09e1d4df7e24fcd5003e"
    "8e79367d8e16630b36a2485fae2d42df8b828b573df4b9ed3a1af671e8de6add92041fa6"
    "7a4f7f1ce2c7a1409f9c0e69183c49c4c722806c9822ffd022d4ac4a9b0dd5708c3250"
    "02a05726f96297e8f1e32cce4a3f8bf7b56cb17d02d1e62b2047ffac74adbb7f5cafb118"
    "108b7538a6561b8f87594f5480c9561e7a594cd8f4cb1b8abaa198ee175c7a28e7658d67"
    "fea0c782a1c281d4c7b5a61511d3f80007bda0e61319ced80a150e99dde76be294751198"
    "cb7e065d4a54ddfbc6783d339689a3fedeb3d7ecda364780ed44e9cba0acd48d85e5210c"
    "b7f4cf44ea585def989d43897481a2271fa4f13296bf2944afd810cce29e0bfba569a299"
    "4991e9d9dd0f3ddc34484a3bff4bcdc8ef58e971eb207836ace8d4ae137717792938206e"
    "a07d3f534583cb4b69dfe30d025ece5bf8afb4797628513800098aff10a4a382ae521c38"
    "84149ae45e1d0b977a7b2676ce31eb627033a8a64fd9469e1b6ccadbd9"
)

# ═══════════════════════════════════════════════════════════════
# SAMI — প্রোটোবাফ সহায়ক ফাংশন
# ═══════════════════════════════════════════════════════════════

def _pb_varint(n):
    """SAMI — ভ্যারিয়েন্ট এনকোড"""
    if n < 0:
        n = (1 << 64) + n
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            b |= 0x80
        out.append(b)
        if not n:
            break
    return bytes(out)


def _pb_tag(f, w):
    """SAMI — ট্যাগ তৈরি"""
    return _pb_varint((f << 3) | w)


def _pb_field(f, v):
    """SAMI — প্রোটোবাফ ফিল্ড এনকোড"""
    if isinstance(v, bool):
        v = int(v)
    if isinstance(v, int):
        return _pb_tag(f, 0) + _pb_varint(v)
    if isinstance(v, str):
        d = v.encode('utf-8')
        return _pb_tag(f, 2) + _pb_varint(len(d)) + d
    if isinstance(v, (bytes, bytearray)):
        d = bytes(v)
        return _pb_tag(f, 2) + _pb_varint(len(d)) + d
    return b""


def _read_varint(data, pos):
    """SAMI — ভ্যারিয়েন্ট পড়া"""
    r = 0
    s = 0
    while pos < len(data):
        b = data[pos]
        pos += 1
        r |= (b & 0x7F) << s
        if not (b & 0x80):
            break
        s += 7
    return r, pos


def _parse_protobuf(data: bytes) -> dict:
    """SAMI — প্রোটোবাফ পার্সার"""
    fields = {}
    pos = 0
    n = len(data)
    while pos < n:
        try:
            key, pos = _read_varint(data, pos)
        except Exception:
            break
        fn = key >> 3
        wt = key & 7
        try:
            if wt == 0:
                v, pos = _read_varint(data, pos)
            elif wt == 2:
                ln, pos = _read_varint(data, pos)
                v = data[pos:pos + ln]
                pos += ln
            elif wt == 5:
                v = data[pos:pos + 4]
                pos += 4
            elif wt == 1:
                v = data[pos:pos + 8]
                pos += 8
            else:
                break
        except Exception:
            break
        fields.setdefault(fn, []).append(v)
    return fields


def _get_field(fields, n):
    """SAMI — ফিল্ড মান বের করা"""
    v = fields.get(n)
    if v is None:
        return None
    return v[0] if isinstance(v, list) else v


# ═══════════════════════════════════════════════════════════════
# SAMI — AES সহায়ক
# ═══════════════════════════════════════════════════════════════

async def aes_encrypt(payload: bytes, key: bytes, iv: bytes) -> bytes:
    """SAMI — AES-CBC এনক্রিপশন"""
    cipher = AES.new(key, AES.MODE_CBC, iv)
    return cipher.encrypt(pad(payload, AES.block_size))


def aes_decrypt(key, iv, cipher: bytes) -> bytes:
    """SAMI — AES-CBC ডিক্রিপশন (ম্যানুয়াল প্যাডিং অপসারণ)"""
    d = AES.new(key, AES.MODE_CBC, iv).decrypt(cipher)
    pl = d[-1]
    if 1 <= pl <= 16:
        d = d[:-pl]
    return d


# ═══════════════════════════════════════════════════════════════
# SAMI — গেস্ট OAuth (গেস্ট অ্যাক্সেস টোকেন)
# ═══════════════════════════════════════════════════════════════

async def get_access_token(client_http, uid, password):
    """SAMI — গেস্ট OAuth টোকেন সংগ্রহ"""
    url = "https://100067.connect.garena.com/api/v2/oauth/guest/token:grant"
    headers = {
        "User-Agent": "GarenaMSDK/4.0.19P4(G011A ;Android 9;en;US;)",
        "Content-Type": "application/json; charset=utf-8",
    }
    payload = {
        "client_id": 100067,
        "client_secret": "2ee44819e9b4598845141067b281621874d0d5d7af9d8f7e00c1e54715b7d1e3",
        "client_type": 2,
        "device_id": "",
        "password": str(password),
        "response_type": "token",
        "uid": int(uid),
    }
    for attempt in range(3):
        try:
            r = await client_http.post(url, headers=headers, json=payload)
            if r.status_code in (200, 201):
                j = r.json()
                if j.get("code") == 0:
                    d = j.get("data", {})
                    return d.get("open_id"), d.get("access_token"), 4
            print(f"[SAMI OAuth {attempt+1}] HTTP {r.status_code}: {r.text[:200]}")
        except Exception as e:
            print(f"[SAMI OAuth {attempt+1}] সমস্যা: {e}")
        await asyncio.sleep(0.8)
    return None


# ═══════════════════════════════════════════════════════════════
# SAMI — MajorLogin পেলোড তৈরি
# ═══════════════════════════════════════════════════════════════

async def build_majorlogin_payload(open_id, access_token, platform, client_version,
                                    client_ip=None, region="BD"):
    """SAMI — MajorLogin এর জন্য সম্পূর্ণ প্রোটোবাফ পেলোড তৈরি"""
    P = {}
    P[3]  = time.strftime("%Y-%m-%d %H:%M:%S")
    P[4] = "free fire"
    P[5] = 4
    P[7] = str(client_version)
    P[8]= "Android OS 11 / API-30 (RP1A.200720.012/P7UH_JDC)"
    P[9] = "Handheld"
    P[10] = "Grameenphone" if region == "BD" else "JIO"
    P[11] = "CarrierDataNetwork"
    P[12] = 1080
    P[13] = 2400
    P[14] = "409"
    P[15] = "ARM64 FP ASIMD AES VMH | 3052 | 10"
    P[16] = 4086
    P[17] =  "Adreno (TM) 730"
    P[18] = "OpenGL ES 3.2 v1.r42p1"
    P[19] = "Google|34b05560-0abf-4641-bbfa-9f7f494c95ff"
    if client_ip:
        P[20] = str(client_ip)
    P[21] = REGION_LANG.get(region, "en")
    P[22] = str(open_id)
    P[23] = "4"
    P[24] = "Handheld"
    P[25] = _pb_field(6, 55) + _pb_field(8, 81)
    P[29] = str(access_token)
    P[30] = 1
    P[41] = P[10]
    P[42] = "CarrierDataNetwork"
    P[57] = "1ac4b80ecf0478a44203bf8fac6120f5"
    P[60] = 84552
    P[61] = 72757
    P[62] = 4425
    P[63] = 2992
    P[64] = 72757
    P[65] = 84552
    P[66] = 72757
    P[67] = 84552
    P[73] = 2
    P[74] = "/data/app/~~p7Uh_JDc-8hCjRgLvsaRqg==/com.garena.game.ffi-com74619==/lib/arm64"
    P[76] = 2
    P[77] = "8f5243298552d35a99f44ee9a6bb3b6f|/data/app/~~p7Uh_JDc-8hCjRgLvsaRqg==/com.garena.game.ffi-com98409==/base.apk"
    P[78] = 2
    P[79] = 2
    P[81] = "64"
    P[83] = "2019118527"
    P[85] = 3
    P[86] = "OpenGLES3"
    P[87] = 8191
    P[88] = 4
    P[89] = b"FwQVTgUPX1UaUllDDwcWCRBpWAUOUgsvA1snWlBaO1kFYg=="
    P[90] = "Dhaka" if region == "BD" else "Mumbai"
    P[92] = 8780
    P[93] = "android"
    P[94] = ("dTGvSqQioY7Spebge98lrZ5DcfRsOpJRMeN6AEY6epbS6YzRZ9mJbHYR")
    P[95] = 111207
    P[96] = '{"cur_rate":[60,90,120],"support_etc2":false}'
    P[97] = 1
    P[99] = "4"
    P[100] = "4"
    P[102] = "QlAWEgBdXgBKVw9EXgcWDkpuDwIPXQ99XA98C1NdbQ8CYg=="
    P[103] = 1
    P[104] = 43321
    P[105] = 1
    P[106] = "https://dl.ak.freefiremobile.com/live/ABHotUpdates/|https://core-ak.freefiremobile.com/live/ABHotUpdates/|6a424c8e961f5b2ca2bb70259b5a2685"
    P[107] = "1.108e74e66cea27d2"
    P[108] = bytes.fromhex(FIELD_108_HEX)

    proto_bytes = b""
    for f, v in P.items():
        proto_bytes += _pb_field(f, v)

    return await aes_encrypt(proto_bytes, AES_KEY, AES_IV)

# ═══════════════════════════════════════════════════════════════
# SAMI — MajorLogin কল
# ═══════════════════════════════════════════════════════════════

async def send_majorlogin(client_http, data, release_version, server_url):
    """SAMI — MajorLogin অনুরোধ পাঠানো ও প্রতিক্রিয়া ডিকোড"""
    try:
        url = server_url.rstrip('/') + "/MajorLogin"
        hdrs = DEFAULT_HEADERS.copy()
        hdrs["ReleaseVersion"] = str(release_version)
        hdrs["X-GA-SV"] = str(int(time.time()))
        r = await client_http.post(url, headers=hdrs, data=data)
        print(f"[SAMI MajorLogin] HTTP {r.status_code} | {len(r.content)} বাইট")
        if r.status_code not in (200, 201) or len(r.content) < 40:
            print(f"[SAMI MajorLogin ব্যর্থ] {r.text[:300]}")
            return None

        raw = r.content
        fields = None
        # বিভিন্ন অফসেটে পার্স করার চেষ্টা
        for method, body in [("raw", raw), ("skip64", raw[64:]),
                             ("skip32", raw[32:]), ("skip16", raw[16:])]:
            try:
                parsed = _parse_protobuf(body)
                if 8 in parsed:
                    fields = parsed
                    print(f"[SAMI MajorLogin] {method} দিয়ে ডিকোড সফল")
                    break
            except Exception:
                pass

        if not fields:
            for skip in (0, 16, 32, 64):
                try:
                    body = raw[skip:]
                    if len(body) % 16 != 0:
                        continue
                    dec = aes_decrypt(AES_KEY, AES_IV, body)
                    parsed = _parse_protobuf(dec)
                    if 8 in parsed:
                        fields = parsed
                        print(f"[SAMI MajorLogin] aes_skip_{skip} দিয়ে ডিকোড সফল")
                        break
                except Exception:
                    pass

        if not fields:
            print("[SAMI MajorLogin] ডিকোড ব্যর্থ")
            return None

        def _s(v):
            if v is None: return None
            if isinstance(v, bytes):
                try: return v.decode('utf-8')
                except UnicodeDecodeError: return None
            return str(v)

        return {
            "token":      _s(_get_field(fields, 8)),
            "url":        _s(_get_field(fields, 10)),
            "key":        _get_field(fields, 22) or AES_KEY,
            "iv":         _get_field(fields, 23) or AES_IV,
            "account_id": _get_field(fields, 1),
            "region":     _s(_get_field(fields, 2)),
            "timestamp":  _get_field(fields, 21) or int(time.time()),
        }
    except Exception as e:
        print(f"[SAMI MajorLogin ত্রুটি] {e}")
        return None


# ═══════════════════════════════════════════════════════════════
# SAMI — GetLoginData কল
# ═══════════════════════════════════════════════════════════════

async def send_getlogin(client_http, data, base_url, token, release_version):
    """SAMI — GetLoginData অনুরোধ পাঠানো"""
    try:
        url = base_url.rstrip('/') + "/GetLoginData"
        hdrs = DEFAULT_HEADERS.copy()
        hdrs["ReleaseVersion"] = str(release_version)
        hdrs["Authorization"] = f"Bearer {token}"
        hdrs["X-GA-SV"] = str(int(time.time()))
        r = await client_http.post(url, headers=hdrs, data=data)
        print(f"[SAMI GetLoginData] HTTP {r.status_code} | {len(r.content)} বাইট")
        if r.status_code not in (200, 201):
            return None

        raw = r.content
        fields = None
        for body in (raw, raw[64:], raw[32:]):
            try:
                parsed = _parse_protobuf(body)
                if parsed and len(parsed) > 3:
                    fields = parsed
                    break
            except Exception:
                pass

        if not fields:
            for skip in (0, 16, 32, 64):
                try:
                    body = raw[skip:]
                    if len(body) % 16 != 0:
                        continue
                    dec = aes_decrypt(AES_KEY, AES_IV, body)
                    parsed = _parse_protobuf(dec)
                    if parsed and len(parsed) > 3:
                        fields = parsed
                        break
                except Exception:
                    pass

        if not fields:
            return None

        def _s(v):
            if v is None: return None
            if isinstance(v, bytes):
                try: return v.decode('utf-8')
                except UnicodeDecodeError: return None
            return str(v)

        return {
            "online_addr":  _s(_get_field(fields, 14)) or "0.0.0.0:0",
            "chat_addr":    _s(_get_field(fields, 32)),
            "account_name": _s(_get_field(fields, 4)) or "অজানা",
        }
    except Exception as e:
        print(f"[SAMI GetLoginData ত্রুটি] {e}")
        return None


# ═══════════════════════════════════════════════════════════════
# SAMI — ভার্সন কনফিগারেশন
# ═══════════════════════════════════════════════════════════════

async def version_config(client_http, region="BD"):
    """SAMI — সার্ভার ভার্সন তথ্য সংগ্রহ"""
    lang = REGION_LANG.get(region, "en")
    api_url = (f"https://version.ggwhitehawk.com/live/ver.php"
               f"?version=1.135.3&lang={lang}&device=android&channel=android"
               f"&appstore=googleplay&region={region}")
    try:
        r = await client_http.get(api_url)
        data = r.json()
        return (data.get("latest_release_version", "OB56"),
                data.get("remote_version", "1.135.3"),
                data.get("server_url", "https://loginbp.ppmainecoonghj.com"))
    except Exception as e:
        print(f"[SAMI ভার্সন কনফিগ ত্রুটি] {e}")
        return ("OB56", "1.135.3", "https://loginbp.ppmainecoonghj.com")


# ═══════════════════════════════════════════════════════════════
# SAMI — মূল লগইন প্রক্রিয়া
# ═══════════════════════════════════════════════════════════════

async def do_login(uid, password, region_pref="BD", client_ip=None):
    """SAMI — সম্পূর্ণ লগইন প্রক্রিয়া (OAuth → MajorLogin → GetLoginData)"""
    async with httpx.AsyncClient(verify=False, timeout=20.0) as client:
        print("[SAMI] ভার্সন কনফিগ সংগ্রহ হচ্ছে...")
        rel, cver, srv = await version_config(client, region_pref)
        print(f"[SAMI] রিলিজ={rel} | ভার্সন={cver} | সার্ভার={srv}")

        print("[SAMI] OAuth টোকেন সংগ্রহ হচ্ছে...")
        tg = await get_access_token(client, uid, password)
        if not tg:
            print("[SAMI] ❌ OAuth ব্যর্থ হয়েছে")
            return None
        open_id, access_token, platform = tg
        print(f"[SAMI] ✅ open_id={open_id}")

        print("[SAMI] MajorLogin পেলোড তৈরি হচ্ছে...")
        payload = await build_majorlogin_payload(
            open_id, access_token, platform, cver,
            client_ip=client_ip, region=region_pref)

        print("[SAMI] MajorLogin অনুরোধ পাঠানো হচ্ছে...")
        major = await send_majorlogin(client, payload, rel, srv)
        if not major or not major.get("token"):
            print("[SAMI] ❌ MajorLogin ব্যর্থ হয়েছে")
            return None

        base = major.get("url") or srv
        if not base.startswith("http"):
            base = "https://" + base

        print("[SAMI] GetLoginData অনুরোধ পাঠানো হচ্ছে...")
        gl = await send_getlogin(client, payload, base, major["token"], rel)
        if not gl:
            print("[SAMI] ❌ GetLoginData ব্যর্থ হয়েছে")
            return None

        oa = gl["online_addr"]
        oip, oport = oa.split(":", 1) if ":" in oa else ("0.0.0.0", "0")
        ca = gl["chat_addr"] or oa
        cip, cport = ca.split(":", 1) if ":" in ca else (oip, oport)

        print(f"[SAMI] ✅ লগইন সফল — অ্যাকাউন্ট: {gl.get('account_name', 'অজানা')}")
        print(f"[SAMI] অনলাইন ঠিকানা: {oip}:{oport}")
        print(f"[SAMI] চ্যাট ঠিকানা: {cip}:{cport}")

        return {
            "bot_uid":      str(major["account_id"]),
            "token":        major["token"],
            "region":       major.get("region") or region_pref,
            "key":          major.get("key") or AES_KEY,
            "iv":           major.get("iv") or AES_IV,
            "timestamp":    major.get("timestamp") or int(time.time()),
            "online_ip":    oip,
            "online_port":  oport,
            "chat_ip":      cip,
            "chat_port":    cport,
            "account_name": gl.get("account_name", "অজানা"),
            "clan_id":      None,
            "clan_data":    None,
            "server_url":   base,
        }