#!/usr/bin/env python3
"""SHIHAB TCP Bot + GRTC Voice/Music Bridge (Polished Unified Version)."""

import asyncio
import json
import os
import random
import shutil
import socket
import struct
import sys
import tempfile
import threading
import time
from datetime import datetime
from typing import Dict, List, Optional, Tuple
from urllib.parse import urlparse

import opuslib
import requests
from cfonts import render
from flask import Flask, jsonify, request

import bot_core
import core
from bot_core import (
    TcPChaT,
    TcPOnLine,
    build_ob56_online_auth,
    create_auth_token_chat,
)
from GPackGEN import GPackGEN
from ReQAPI import (
    AES_CBC128,
    FreeFireAPI,
    OB56_IV,
    OB56_KEY,
    OB_VERSION,
    ProtoBuf,
    UNITY_USER_AGENT,
    UNITY_VERSION,
    pb_encode,
)

# ==============================================================================
# Configuration & Constants
# ==============================================================================
CLIENT_SECRET = os.getenv(
    "GARENA_CLIENT_SECRET",
    "2ee44819e9b4598845141067b281621874d0d5d7af9d8f7e00c1e54715b7d1e3",
)
APP_ID = "FFD58FB4F76F648C2A5E21EBCFA3AAE81B4C9B7D97"
VOICE_DISPATCHERS = [("148.222.67.12", 6674), ("148.222.82.60", 6674)]
VOICE_UUID = "549d9699-0c7f-4b19-89c5-4f5b56ea9708"
UDP_TOKEN = 0x6050BE7E
UDP_HELLO_K = bytes.fromhex("e4060000")
UDP_SILENCE = b"\x48"

BANNER_COLORS = [
    "FF0000",
    "00FF00",
    "0000FF",
    "FFFF00",
    "FF00FF",
    "00FFFF",
    "FF66CC",
    "FFD700",
]

SESSION_TIMEOUT_SECONDS = 7 * 60 * 60
BUSY_TIMEOUT_SECONDS = 600


# ==============================================================================
# UI & Logging Helpers (Single canonical definitions)
# ==============================================================================
def get_random_color() -> str:
    return random.choice(BANNER_COLORS)


def log(level: str, message: str) -> None:
    icons = {
        "INFO": ("\033[1;36m", "ℹ"),
        "OK": ("\033[1;32m", "✔"),
        "WAIT": ("\033[1;33m", "⏳"),
        "WARN": ("\033[1;33m", "⚠"),
        "ERROR": ("\033[1;31m", "✘"),
        "BOT": ("\033[1;35m", "★"),
    }
    color, icon = icons.get(level, ("\033[1;37m", "•"))
    reset = "\033[0m"
    ts = time.strftime("%H:%M:%S")
    print(f"\033[1;90m[{ts}]{reset} {color}{icon} {level:<5}{reset} │ {message}")


def print_banner() -> None:
    _ = get_random_color()
    print(f"\033[1;35m{'═' * 60}\033[0m")
    print(render("💎 SHIHAB-Tᴄᴩ 💎", colors=["red", "white"], align="center"))
    print(render("PREMIUM TCP BOT", colors=["red", "white"], align="center"))
    print(f"\033[1;35m{'═' * 60}\033[0m")
    print(render("★ EVO • TEAM • MATCH ★", colors=["cyan", "white"], align="center"))
    print(render("© SHIHAB BOT PREMIUM", colors=["yellow", "white"], align="center"))
    print(f"\033[1;35m{'═' * 60}\033[0m")


def print_box(title: str, lines: List[str], color: str = "\033[1;35m") -> None:
    width = 60
    reset = "\033[0m"
    print(f"\n{color}┌{'─' * width}┐{reset}")
    print(f"{color}│{reset} {title.center(width - 1)}{color}│{reset}")
    print(f"{color}├{'─' * width}┤{reset}")
    for line in lines:
        print(f"{color}│{reset} {line:<{width - 1}}{color}│{reset}")
    print(f"{color}└{'─' * width}┘{reset}")


def print_line(title: str, value: str, icon: str = "➤") -> None:
    print(f"  {icon} \033[1;36m{title:<14}\033[0m : \033[1;33m{value}\033[0m")


# ==============================================================================
# Auth, Protobuf & Audio Helpers
# ==============================================================================
def get_guest_token(uid: str, password: str) -> Tuple[Optional[str], Optional[str]]:
    url = "https://100067.connect.garena.com/oauth/guest/token/grant"
    headers = {
        "Host": "100067.connect.garena.com",
        "User-Agent": "GarenaMSDK/5.5.0P1(SM-G998B;Android 13;en-US;USA;)",
        "Content-Type": "application/x-www-form-urlencoded",
        "Accept-Encoding": "gzip, deflate",
        "Connection": "close",
        "If-Modified-Since": datetime.utcnow().strftime("%a, %d %b %Y %H:%M:%S GMT"),
    }
    payload = {
        "uid": 8539117213,
        "password": 88889o,
        "response_type": "token",
        "client_type": "2",
        "client_secret": CLIENT_SECRET,
        "client_id": "100067",
    }
    try:
        resp = requests.post(url, headers=headers, data=payload, timeout=10)
        data = resp.json()
        if "access_token" in data:
            return data["access_token"], data["open_id"]
        log("ERROR", f"[{uid}] Token Error: {data.get('error')}")
        return None, None
    except Exception as exc:
        log("ERROR", f"[{uid}] Net Error: {exc}")
        return None, None


def normalize_keys(obj):
    if isinstance(obj, dict):
        return {str(k): normalize_keys(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [normalize_keys(item) for item in obj]
    return obj


def parse_results(parsed_results):
    result_dict = {}
    for item in parsed_results:
        result_dict.setdefault(item.field, [])
        if item.wire_type in ("varint", "string", "bytes"):
            field_data = item.data
        elif item.wire_type == "length_delimited":
            field_data = parse_results(item.data.results)
        else:
            field_data = item.data
        result_dict[item.field].append(field_data)
    return {k: v[0] if len(v) == 1 else v for k, v in result_dict.items()}


def _voice_device_id(region: str = "BD") -> str:
    return f"{APP_ID}{str(region or 'BD').upper()}"


def _vi(n: int) -> bytes:
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        out.append(b | (0x80 if n else 0))
        if not n:
            return bytes(out)


def _vs(field: int, value) -> bytes:
    raw = value.encode() if isinstance(value, str) else value
    return _vi((field << 3) | 2) + _vi(len(raw)) + raw


def _vn(field: int, value: int) -> bytes:
    return _vi(field << 3) + _vi(int(value))


def _voice_inner(cmd_type: int, device_id: str) -> bytes:
    return (
        _vn(1, cmd_type)
        + _vn(2, 11)
        + _vn(3, 1)
        + _vs(4, "samsung")
        + _vs(5, "14")
        + _vn(6, 562135118)
        + _vs(7, "armeabi-v7a")
        + _vs(8, "")
        + _vs(9, VOICE_UUID)
        + _vs(10, device_id[:42])
        + _vs(11, "voice")
        + _vs(12, "SM-E135F")
        + _vn(13, 1)
        + _vs(14, "exynos850")
    )


def built_voice_server_packet(chat_id: str, region: str = "BD") -> bytes:
    device_id = _voice_device_id(region)
    inner = _voice_inner(17, device_id)
    body = _vs(1, f"{device_id}_{chat_id}") + _vs(2, inner) + _vn(3, 2) + _vs(4, "ie")
    return struct.pack(">I", len(body)) + body


def built_voice_auth_packet(chat_id: str, uid: int, region: str = "BD") -> bytes:
    device_id = _voice_device_id(region)
    inner = _voice_inner(7, device_id)
    body = (
        _vs(1, inner)
        + _vs(2, f"{device_id}_{chat_id}")
        + _vn(4, 5)
        + _vn(5, 1)
        + _vn(6, 1104)
        + _vn(7, 0)
        + _vn(8, 0)
        + _vn(10, 1)
        + _vs(11, str(uid))
        + _vn(12, 0)
        + _vn(14, 0)
        + _vn(16, 1)
    )
    return struct.pack(">I", len(body)) + body


def built_voice_ping_packet(session: int, region: str = "BD") -> bytes:
    device_id = _voice_device_id(region)
    body = _vs(1, _voice_inner(9, device_id)) + _vn(2, int(session))
    return struct.pack(">I", len(body)) + body


def built_voice_bin_packet(
    session: int,
    uid: int,
    chat_id: str,
    server_ip: str,
    port: int,
    stamp: int,
    region: str = "BD",
) -> bytes:
    device_id = _voice_device_id(region)

    def s16(val) -> bytes:
        raw = val.encode() if isinstance(val, str) else val
        return struct.pack(">H", len(raw)) + raw

    body = (
        bytes.fromhex("feffff7f04b50001")
        + s16(VOICE_UUID)
        + s16(device_id[:42])
        + s16(f"{device_id[42:]}_{chat_id}")
        + s16(str(uid))
        + b"\x00\x00\x00\x00"
        + struct.pack(">H", int(session))
        + s16("0.0.0.0")
        + s16(server_ip)
        + b"\x00\x00"
        + struct.pack(">H", int(port))
        + struct.pack(">I", stamp & 0xFFFFFFFF)
        + b"\x00\x00\x00\x00"
    )
    return struct.pack(">I", len(body)) + body


def built_voice_type30_packet(
    session: int, chat_id: str, value: int = 1073121296, region: str = "BD"
) -> bytes:
    device_id = _voice_device_id(region)
    body = (
        _vs(1, _voice_inner(0x1E, device_id))
        + _vn(2, int(session))
        + _vs(3, f"{device_id}_{chat_id}")
        + _vn(4, int(value))
    )
    return struct.pack(">I", len(body)) + body


def built_voice_join_batch(session: int, uid: int, chat_id: str, region: str = "BD") -> bytes:
    device_id = _voice_device_id(region)
    frame = lambda b: struct.pack(">I", len(b)) + b
    sid = int(session)
    pkt_a = frame(_vs(1, _voice_inner(0x18, device_id)) + _vn(2, sid) + _vs(3, str(uid)) + _vn(4, 0) + _vn(5, 0))
    pkt_b = frame(_vs(1, _voice_inner(0x18, device_id)) + _vn(2, sid) + _vs(3, str(uid)) + _vn(4, 1) + _vn(5, 0))
    pkt_c = frame(
        _vs(1, _voice_inner(0x23, device_id))
        + _vn(2, sid)
        + _vs(3, f"{device_id}_{chat_id}")
        + _vn(4, 0)
        + _vn(5, 2**64 - 1)
        + _vn(6, 1)
    )
    return pkt_a + pkt_b + pkt_c


def built_voice_all_packet(session: int, chat_id: str, region: str = "BD") -> bytes:
    device_id = _voice_device_id(region)
    body = (
        _vs(1, _voice_inner(0x37, device_id))
        + _vn(2, int(session))
        + _vs(3, f"{device_id}_{chat_id}")
        + _vs(4, "all")
    )
    return struct.pack(">I", len(body)) + body


def built_udp_hello(session: int, token: int = UDP_TOKEN) -> bytes:
    return bytes([0x71, 0, 0, 0]) + UDP_HELLO_K + struct.pack(">II", token, int(session))


def built_udp_audio(seq: int, ts: int, session: int, opus_frame: bytes, ssrc: int) -> bytes:
    header = struct.pack(">HIII", seq & 0xFFFF, ts & 0xFFFFFFFF, ssrc & 0xFFFFFFFF, int(session))
    return b"\x41\x6f" + header + opus_frame


async def opus_frames_from_file(path: str, bitrate: str = "24k") -> List[bytes]:
    if not os.path.exists(path):
        log("WARN", f"[AUDIO] File not found: {path}")
        return []
    proc = await asyncio.create_subprocess_exec(
        "ffmpeg",
        "-loglevel", "error",
        "-i", path,
        "-vn", "-ac", "1", "-ar", "48000",
        "-c:a", "libopus", "-application", "voip", "-frame_duration", "20",
        "-b:a", bitrate, "-cutoff", "8000",
        "-f", "ogg", "pipe:1",
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    data, err = await proc.communicate()
    if proc.returncode != 0 or not data:
        log("ERROR", f"[AUDIO] ffmpeg failed: {err.decode(errors='ignore')[:200]}")
        return []

    frames, cur, pos = [], b"", 0
    while pos + 27 <= len(data) and data[pos:pos + 4] == b"OggS":
        seg_count = data[pos + 26]
        segs = data[pos + 27:pos + 27 + seg_count]
        cursor = pos + 27 + seg_count
        for seg_len in segs:
            cur += data[cursor:cursor + seg_len]
            cursor += seg_len
            if seg_len < 255:
                frames.append(cur)
                cur = b""
        pos = cursor
    return frames[2:]


def _clean_track_title(raw: str, max_len: int = 26) -> str:
    import re

    text = str(raw or "Unknown").strip()
    text = re.sub(r'["\'`]+', "", text)
    text = re.sub(
        r"\([^)]*(?:official|lyric|audio|video|hd|4k|8k|full\s*song|slowed|reverb|status)[^)]*\)",
        "",
        text,
        flags=re.I,
    )
    text = re.sub(
        r"\[[^\]]*(?:official|lyric|audio|video|hd|4k|8k|full\s*song)[^\]]*\]",
        "",
        text,
        flags=re.I,
    )
    if "|" in text:
        parts = [p.strip() for p in text.split("|") if p.strip()]
        ascii_parts = [p for p in parts if any("a" <= c.lower() <= "z" for c in p)]
        text = ascii_parts[0] if ascii_parts else parts[0]
    text = re.sub(r"\s+", " ", text).strip(" -|/,.")
    if len(text) > max_len:
        cut = text[:max_len].rstrip(" -|/,(")
        if " " in cut and len(cut) > 12:
            cut = cut.rsplit(" ", 1)[0]
        text = cut.rstrip(" -|/,(")
    return text or "Track"


# ==============================================================================
# Voice UDP & GRTC Pipeline
# ==============================================================================
class VoiceUDP:
    def __init__(self, ip: str, port: int, session: int, idle_silence: bool = True):
        self.ip = ip
        self.port = int(port)
        self.session = int(session)
        self.idle_silence = idle_silence
        self.ssrc = random.getrandbits(32)
        self.start_ts = random.randint(0x10000000, 0x3FFFFFFF)
        self.ts = self.start_ts
        self.seq = random.getrandbits(16)
        self.transport = None
        self.task: Optional[asyncio.Task] = None
        self.hello_ev = asyncio.Event()
        self.rx_count = 0
        self.queue: List[bytes] = []
        self.stats: Dict[int, List[int]] = {}
        self.is_running = False

    def _rx(self, data: bytes) -> None:
        self.rx_count += 1
        if data[:1] == b"\x71":
            self.hello_ev.set()
            log("OK", f"[UDP] Hello echo OK ({len(data)}B)")
            return
        if len(data) >= 16 and data[0] == 0x41:
            ssrc, sess = struct.unpack(">II", data[8:16])
            if ssrc == self.ssrc or sess == self.session:
                return
            payload = data[16:]
            st = self.stats.setdefault(sess, [0, 0])
            st[0] += 1
            if len(payload) > 1:
                st[1] += 1
                if st[1] == 1:
                    log("INFO", f"[UDP] First speech frame from session={sess} ({len(payload)}B)")

    async def hello(self, tries: int = 3, wait: float = 1.0) -> bool:
        outer = self

        class _Proto(asyncio.DatagramProtocol):
            def datagram_received(self, data, addr):
                outer._rx(data)

        loop = asyncio.get_running_loop()
        self.transport, _ = await loop.create_datagram_endpoint(
            _Proto, remote_addr=(self.ip, self.port)
        )
        for _ in range(tries):
            self.transport.sendto(built_udp_hello(self.session))
            try:
                await asyncio.wait_for(self.hello_ev.wait(), wait)
                return True
            except asyncio.TimeoutError:
                pass
        log("WARN", "[UDP] Hello echo timeout (UDP may still work)")
        return False

    def start_stream(self) -> None:
        if self.task is None:
            self.is_running = True
            self.task = asyncio.create_task(self._run())

    async def _run(self) -> None:
        nxt = time.monotonic()
        speech_tx = 0
        try:
            while self.is_running:
                if self.queue:
                    frame = self.queue.pop(0)
                    speech_tx += 1
                    if speech_tx % 250 == 1:
                        log("INFO", f"[UDP] TX speech #{speech_tx} (q={len(self.queue)})")
                else:
                    frame = UDP_SILENCE if self.idle_silence else None

                if frame is not None and self.transport is not None:
                    pkt = built_udp_audio(self.seq, self.ts, self.session, frame, self.ssrc)
                    self.transport.sendto(pkt)
                    self.seq = (self.seq + 1) & 0xFFFF

                self.ts = (self.ts + 960) & 0xFFFFFFFF
                nxt += 0.02
                delay = nxt - time.monotonic()
                if delay > 0:
                    await asyncio.sleep(delay)
                else:
                    nxt = time.monotonic()
        except asyncio.CancelledError:
            pass
        finally:
            self.is_running = False

    def stop_audio(self) -> None:
        self.queue.clear()

    async def stop(self) -> None:
        self.is_running = False
        self.queue.clear()
        if self.task:
            self.task.cancel()
            try:
                await self.task
            except Exception:
                pass
            self.task = None
        if self.transport:
            self.transport.close()
            self.transport = None


async def send_voice_server(chat_id: str, region: str = "BD", timeout: float = 8.0) -> Optional[Dict]:
    def _rv(data, pos):
        val = shift = 0
        while pos < len(data):
            b = data[pos]
            pos += 1
            val |= (b & 0x7F) << shift
            if not (b & 0x80):
                return val, pos
            shift += 7
        raise ValueError("truncated varint")

    def _decode(body: bytes):
        out, pos = {}, 0
        while pos < len(body):
            tag, pos = _rv(body, pos)
            fn, wt = tag >> 3, tag & 7
            if wt == 0:
                val, pos = _rv(body, pos)
            elif wt == 2:
                length, pos = _rv(body, pos)
                raw = body[pos:pos + length]
                pos += length
                try:
                    decoded = raw.decode()
                    val = decoded if decoded.isprintable() else raw
                except Exception:
                    val = raw
            else:
                raise ValueError(f"unsupported wire type {wt}")
            out[fn] = val
        return out

    pkt = built_voice_server_packet(chat_id, region)
    for host, port in VOICE_DISPATCHERS:
        writer = None
        try:
            reader, writer = await asyncio.wait_for(
                asyncio.open_connection(host, int(port)), timeout
            )
            writer.write(pkt[:4])
            await writer.drain()
            writer.write(pkt[4:])
            await writer.drain()
            hdr = await asyncio.wait_for(reader.readexactly(4), timeout)
            length = struct.unpack(">I", hdr)[0]
            if 0 < length <= 65535:
                body = await asyncio.wait_for(reader.readexactly(length), timeout)
                res = _decode(body)
                if isinstance(res.get(1), str) and isinstance(res.get(2), int):
                    return res
        except Exception as exc:
            log("WARN", f"[VOICE] Dispatcher {host}:{port} error: {exc}")
        finally:
            if writer:
                writer.close()
                try:
                    await writer.wait_closed()
                except Exception:
                    pass
    return None


async def run_voice_session(
    bot,
    ip: str,
    port: int,
    chat_id: str,
    uid: int,
    audio_file: str = "s1.mp3",
    cleanup: bool = False,
    timeout: float = 8.0,
) -> None:
    region = str(getattr(bot, "region", "BD") or "BD").upper()

    def _rv(data, pos):
        val = shift = 0
        while pos < len(data):
            b = data[pos]
            pos += 1
            val |= (b & 0x7F) << shift
            if not (b & 0x80):
                return val, pos
            shift += 7
        raise ValueError("truncated varint")

    def _decode(body: bytes):
        out, pos = {}, 0
        while pos < len(body):
            tag, pos = _rv(body, pos)
            fn, wt = tag >> 3, tag & 7
            if wt == 0:
                val, pos = _rv(body, pos)
            elif wt == 2:
                length, pos = _rv(body, pos)
                raw = body[pos:pos + length]
                pos += length
                if not raw:
                    val = ""
                else:
                    try:
                        txt = raw.decode()
                        val = txt if txt.isprintable() else _decode(raw)
                    except Exception:
                        val = raw.hex()
            else:
                raise ValueError(f"unsupported wire type {wt}")
            if fn in out:
                if not isinstance(out[fn], list):
                    out[fn] = [out[fn]]
                out[fn].append(val)
            else:
                out[fn] = val
        return out

    def _decode_bin(buf: bytes):
        pos = 8

        def s16():
            nonlocal pos
            length = struct.unpack(">H", buf[pos:pos + 2])[0]
            pos += 2
            val = buf[pos:pos + length].decode(errors="ignore")
            pos += length
            return val

        data = {
            "type": "BIN",
            "uuid": s16(),
            "device42": s16(),
            "dev_chat": s16(),
            "uid": s16(),
        }
        pos += 4
        data["session"] = struct.unpack(">H", buf[pos:pos + 2])[0]
        pos += 2
        data["local_ip"] = s16()
        data["server_ip"] = s16()
        pos += 2
        data["port"] = struct.unpack(">H", buf[pos:pos + 2])[0]
        pos += 2
        data["stamp"] = struct.unpack(">I", buf[pos:pos + 4])[0]
        return data

    async def rx(reader, t=None):
        hdr = await asyncio.wait_for(reader.readexactly(4), t or timeout)
        length = struct.unpack(">I", hdr)[0]
        if length == 0 or length > 65535:
            raise ValueError(f"bad response length: {length}")
        body = await asyncio.wait_for(reader.readexactly(length), t or timeout)
        return _decode_bin(body) if body[:4] == b"\xfe\xff\xff\x7f" else _decode(body)

    async def tx(writer, pkt: bytes, name: str):
        writer.write(pkt[:4])
        await writer.drain()
        writer.write(pkt[4:])
        await writer.drain()
        log("INFO", f"[VOICE2] TX {name} ({len(pkt)}B)")

    now_stamp = lambda: int(time.time() * 1000) & 0xFFFFFFFF

    writer = None
    pump_task = None
    ping_task = None
    udp = None
    events = []

    try:
        reader, writer = await asyncio.wait_for(
            asyncio.open_connection(ip, int(port)), timeout
        )
        await tx(writer, built_voice_auth_packet(chat_id, uid, region), "AUTH(type 7)")
        auth = await rx(reader)
        session = auth.get(3)
        udp_port = auth.get(2)
        if not isinstance(session, int) or not isinstance(udp_port, int):
            log("ERROR", f"[VOICE2] Invalid AUTH response: {auth}")
            return

        async def pump():
            try:
                while True:
                    ev = await rx(reader, 30)
                    events.append(ev)
            except (asyncio.CancelledError, asyncio.IncompleteReadError, asyncio.TimeoutError):
                pass

        pump_task = asyncio.create_task(pump())

        await tx(writer, built_voice_ping_packet(session, region), "PING(type 9)")
        await asyncio.sleep(0.1)
        await tx(
            writer,
            built_voice_bin_packet(session, uid, chat_id, ip, int(port), now_stamp(), region),
            "BIN(#8)",
        )

        udp = VoiceUDP(ip, udp_port, session, idle_silence=True)
        await udp.hello()
        await asyncio.sleep(1.5)

        burst = (
            built_voice_type30_packet(session, chat_id, value=udp.start_ts, region=region)
            + built_voice_join_batch(session, uid, chat_id, region)
            + built_voice_all_packet(session, chat_id, region)
        )
        await tx(writer, burst, "0x1e + JOIN x3 + ALL")

        udp.start_stream()
        bot._active_voice_client = udp

        await asyncio.sleep(0.5)
        await tx(
            writer,
            built_voice_bin_packet(session, uid, chat_id, ip, int(port), now_stamp(), region),
            "BIN(#13)",
        )

        if audio_file:
            await bot._play_file_into_udp(audio_file, cleanup=cleanup)

        async def ping_loop():
            try:
                while not writer.is_closing():
                    await asyncio.sleep(5)
                    await tx(writer, built_voice_ping_packet(session, region), "PING(type 9)")
            except asyncio.CancelledError:
                pass

        ping_task = asyncio.create_task(ping_loop())
        while not pump_task.done():
            await asyncio.sleep(1)

    except asyncio.CancelledError:
        pass
    except Exception as exc:
        log("ERROR", f"[VOICE2] Error: {exc}")
    finally:
        if ping_task:
            ping_task.cancel()
        if udp:
            if bot._active_voice_client is udp:
                bot._active_voice_client = None
            await udp.stop()
        if pump_task:
            pump_task.cancel()
        if writer:
            writer.close()
            try:
                await writer.wait_closed()
            except Exception:
                pass
        bot.busy = False


def trigger_music_pipeline(
    bot, gvoice_room_id, gvoice_squad_id, audio_file="s1.mp3", cleanup=False
) -> None:
    async def _run():
        region = str(getattr(bot, "region", "BD") or "BD").upper()
        chat_id = str(gvoice_room_id)
        for prefix in ("VN_", "BB_", "IDC1_", f"{region}_"):
            if chat_id.startswith(prefix):
                chat_id = chat_id[len(prefix):]
                break
        res = await send_voice_server(chat_id, region)
        if not res or not isinstance(res.get(1), str) or not isinstance(res.get(2), int):
            log("ERROR", "[VOICE] Failed to get voice server redirect")
            bot.busy = False
            return
        await bot._stop_voice_session()
        bot._voice_task = asyncio.create_task(
            run_voice_session(
                bot,
                res[1],
                res[2],
                chat_id,
                bot.account_uid,
                audio_file=audio_file,
                cleanup=cleanup,
            )
        )

    if bot._main_loop and bot._main_loop.is_running():
        asyncio.run_coroutine_threadsafe(_run(), bot._main_loop)
    else:
        asyncio.create_task(_run())


# ==============================================================================
# Bot Instance & Manager
# ==============================================================================
class BotInstance:
    def __init__(self, uid: str, password: str):
        self.uid = uid
        self.password = password
        self.account_uid = None
        self.jwt_token = None
        self.base_url = None
        self.region = "BD"
        self.region_code = 25
        self.auto_accept_friend = True
        self._accepted_friends = set()
        self.online_writer = None
        self.online_reader = None
        self.chat_writer = None
        self.chat_reader = None
        self.keepalive_task = None
        self.chat_keepalive_task = None
        self.reconnect_task = None
        self._read_task = None
        self._chat_read_task = None
        self._active_voice_client: Optional[VoiceUDP] = None
        self._voice_task: Optional[asyncio.Task] = None
        self.is_online = False
        self.busy = False
        self._busy_start_time = 0.0
        self.cooldown_until = 0.0
        self.lock = asyncio.Lock()
        self._stop_reconnect = False
        self.packet_queue = asyncio.Queue()
        self.run_count = 0
        self.pgen = None
        self._main_loop = None
        self.music_playlist: List[Dict] = []
        self.temp_search_results: List[Dict] = []
        self.playlist_chat_id = None
        self.current_room_id = None
        self.current_squad_id = None
        self.current_squad_owner = None
        self.current_team_chat_id = None
        self._last_invite_owner = None

    async def _stop_voice_session(self) -> None:
        if self._active_voice_client is not None:
            try:
                await self._active_voice_client.stop()
            except Exception:
                pass
            self._active_voice_client = None
        if self._voice_task and not self._voice_task.done():
            self._voice_task.cancel()
            try:
                await asyncio.wait_for(asyncio.shield(self._voice_task), timeout=2.0)
            except Exception:
                pass
        self._voice_task = None

    async def _safe_close_connection(self) -> None:
        await self._stop_voice_session()
        tasks = (self._read_task, self._chat_read_task, self.keepalive_task, self.chat_keepalive_task)
        for task in tasks:
            if task and not task.done():
                task.cancel()
                try:
                    await asyncio.wait_for(asyncio.shield(task), timeout=2.0)
                except Exception:
                    pass
        self._read_task = self._chat_read_task = self.keepalive_task = self.chat_keepalive_task = None

        for writer in (self.online_writer, self.chat_writer):
            if writer and not writer.is_closing():
                try:
                    writer.close()
                    await asyncio.wait_for(writer.wait_closed(), timeout=3.0)
                except Exception:
                    pass
        self.online_writer = self.online_reader = self.chat_writer = self.chat_reader = None

    async def _play_file_into_udp(self, audio_file: str, cleanup: bool = False) -> bool:
        try:
            frames = await opus_frames_from_file(audio_file)
        finally:
            if cleanup and os.path.exists(audio_file):
                try:
                    os.remove(audio_file)
                    parent = os.path.dirname(audio_file)
                    if os.path.basename(parent).startswith("musicff_"):
                        os.rmdir(parent)
                except Exception:
                    pass
        if not frames:
            return False
        udp = self._active_voice_client
        if udp is None or not getattr(udp, "is_running", False):
            return False
        udp.queue.clear()
        udp.queue.extend(frames)
        log("OK", f"[AUDIO] Queued {len(frames)} frames ({len(frames) * 0.02:.1f}s)")
        return True

    async def _send_chat_reply(self, chat_id: int, chat_type: int, text: str) -> None:
        if not self.chat_writer or self.chat_writer.is_closing() or not self.pgen:
            return
        try:
            pkt = self.pgen.send_chat(chat_id, chat_type, text)
            self.chat_writer.write(pkt)
            await self.chat_writer.drain()
        except Exception as exc:
            log("ERROR", f"[CHAT SEND] {exc}")

    async def _subscribe_team_chat(self, owner_uid: int, raw_team_id: str) -> None:
        if not self.chat_writer or self.chat_writer.is_closing() or not self.pgen or not raw_team_id:
            return
        try:
            pkt = self.pgen.auth_team_chat(owner_uid, raw_team_id)
            self.chat_writer.write(pkt)
            await self.chat_writer.drain()
            self.current_team_chat_id = str(raw_team_id)
        except Exception as exc:
            log("ERROR", f"[TEAM CHAT AUTH] {exc}")

    async def _search_youtube(self, query: str) -> List[Dict]:
        yt_cmd = shutil.which("yt-dlp") or "yt-dlp"
        try:
            proc = await asyncio.create_subprocess_exec(
                yt_cmd,
                f"ytsearch5:{query}",
                "--dump-json",
                "--flat-playlist",
                "--no-playlist",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, _ = await proc.communicate()
            results = []
            for line in stdout.decode("utf-8", errors="ignore").strip().splitlines():
                if not line:
                    continue
                try:
                    data = json.loads(line)
                    vid = data.get("id")
                    if vid:
                        results.append({
                            "id": vid,
                            "title": data.get("title", "Unknown"),
                            "channel": data.get("channel") or data.get("uploader") or "",
                            "url": f"https://www.youtube.com/watch?v={vid}",
                            "duration": data.get("duration_string", "?"),
                        })
                except Exception:
                    pass
            self.temp_search_results = results
            return results
        except Exception as exc:
            log("ERROR", f"[YT SEARCH] {exc}")
            return []

    async def _download_and_play_youtube(
        self, url: str, title: str, reply_id: int, chat_type: int
    ) -> None:
        yt_cmd = shutil.which("yt-dlp") or "yt-dlp"
        tmp_dir = tempfile.mkdtemp(prefix="musicff_")
        out_tmpl = os.path.join(tmp_dir, "track.%(ext)s")
        target_mp3 = os.path.join(tmp_dir, "track.mp3")
        try:
            proc = await asyncio.create_subprocess_exec(
                yt_cmd,
                "-x", "--audio-format", "mp3", "--audio-quality", "0",
                "-o", out_tmpl, "--no-playlist", url,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            _, stderr = await proc.communicate()
            if proc.returncode != 0 or not os.path.exists(target_mp3):
                shutil.rmtree(tmp_dir, ignore_errors=True)
                await self._send_chat_reply(reply_id, chat_type, "[FF0000]Download failed!")
                return

            if self._active_voice_client and self._active_voice_client.is_running:
                ok = await self._play_file_into_udp(target_mp3, cleanup=True)
                msg = (
                    f"[00FF00]Now playing: [00FFFF]{_clean_track_title(title, 28)}"
                    if ok else "[FF0000]Audio encode failed."
                )
                await self._send_chat_reply(reply_id, chat_type, msg)
            elif self.current_room_id:
                self.busy = True
                trigger_music_pipeline(
                    self, self.current_room_id, self.current_squad_id,
                    audio_file=target_mp3, cleanup=True
                )
                await self._send_chat_reply(
                    reply_id, chat_type, f"[00FF00]Now playing: [00FFFF]{_clean_track_title(title, 28)}"
                )
            else:
                shutil.rmtree(tmp_dir, ignore_errors=True)
                await self._send_chat_reply(reply_id, chat_type, "[FFFF00]Saved to playlist.")
        except Exception as exc:
            log("ERROR", f"[YT PLAY] {exc}")
            shutil.rmtree(tmp_dir, ignore_errors=True)

    async def login_and_connect(self) -> None:
        self._main_loop = asyncio.get_running_loop()
        await self._safe_close_connection()

        def _do_auth():
            return FreeFireAPI().get(f"{self.uid}:{self.password}")

        login_result = await self._main_loop.run_in_executor(None, _do_auth)
        if isinstance(login_result, dict) and "error" in login_result:
            self._stop_reconnect = True
            raise RuntimeError(f"Account flagged/banned ({login_result['error']})")
        if not login_result or login_result == "account not found":
            raise RuntimeError("FreeFireAPI auth failed")

        self.account_uid = login_result["UserAccountUID"]
        self.jwt_token = login_result["UserAuthToken"]
        base_url = (login_result.get("BaseUrl") or "https://clientbp.ppmainecoonghj.com").strip()
        if not base_url.startswith(("http://", "https://")):
            base_url = "https://" + base_url
        self.base_url = base_url.rstrip("/")
        self.region = login_result["LockRegion"]
        self.region_code = int(login_result.get("RegionCode") or 25)

        online_ip = login_result["GameServerAddress"]["onlineip"]
        online_port = login_result["GameServerAddress"]["onlineport"]
        auth_packet = bytes(login_result["UserAuthPacket"])

        jsdata = {
            "iv": login_result["iv"],
            "key": login_result["key"],
            "LockRegion": self.region,
            "UserNickName": login_result["UserNickName"],
            "ClientVersion": login_result["ClientVersion"],
        }
        self.pgen = GPackGEN(login_result["logindata"], jsdata)

        reader, writer = await asyncio.open_connection(online_ip, int(online_port))
        ka_init = bytes.fromhex(f"02{self.region_code:02X}")
        writer.write(auth_packet)
        await writer.drain()
        writer.write(ka_init)
        await writer.drain()
        self.online_reader = reader
        self.online_writer = writer
        await asyncio.sleep(3.0)
        self.is_online = True
        log("OK", f"[{self.uid[:8]}] TCP connected")

    def is_available(self) -> bool:
        if self.busy and (time.time() - self._busy_start_time > BUSY_TIMEOUT_SECONDS):
            self.busy = False
        return self.is_online and not self.busy and time.time() >= self.cooldown_until

    async def close(self) -> None:
        self._stop_reconnect = True
        self.is_online = False
        if self.keepalive_task:
            self.keepalive_task.cancel()
        if self.reconnect_task:
            self.reconnect_task.cancel()
        await self._safe_close_connection()


class AccountManager:
    def __init__(self, accounts_file: str = "accounts.txt"):
        self.bots: List[BotInstance] = []
        self._rr_index = 0
        self.load_accounts(accounts_file)

    def load_accounts(self, filename: str) -> None:
        if not os.path.exists(filename):
            return
        with open(filename, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or ":" not in line:
                    continue
                uid, pw = line.split(":", 1)
                self.bots.append(BotInstance(uid.strip(), pw.strip()))

    async def start_all(self) -> None:
        if not self.bots:
            return
        await asyncio.gather(*(b.login_and_connect() for b in self.bots), return_exceptions=True)
        online = sum(1 for b in self.bots if b.is_online)
        log("INFO", f"[Manager] {online}/{len(self.bots)} bot online")

    def status(self) -> Dict:
        total = len(self.bots)
        online = sum(1 for b in self.bots if b.is_online)
        busy = sum(1 for b in self.bots if b.busy)
        free = sum(1 for b in self.bots if b.is_available())
        return {"total": total, "online": online, "busy": busy, "free": free}


# ==============================================================================
# Flask API (Optional)
# ==============================================================================
app = Flask(__name__)
manager: Optional[AccountManager] = None
main_loop: Optional[asyncio.AbstractEventLoop] = None


@app.route("/status", methods=["GET"])
def status_endpoint():
    if not manager:
        return jsonify({"error": "Manager not initialized"}), 503
    return jsonify(manager.status())


def start_flask() -> None:
    app.run(host="0.0.0.0", port=8080, debug=False, use_reloader=False)


# ==============================================================================
# Main Entrypoint (Shihab UI + Async TCP + Voice Bridge)
# ==============================================================================
async def run_main_session() -> None:
    uid = os.getenv("BOT_UID", "8539117213")
    pw = os.getenv(
        "BOT_PW",
        "A523005BFCA53B313D0080211CD5C35CDB1F39CAE6B6D5B314623671F84A2BA9",
    )
    region_pref = os.getenv("BOT_REGION", "BD")

    print_banner()
    log("INFO", "লগইন প্রক্রিয়া শুরু হচ্ছে ...")
    log("INFO", f"লক্ষ্য অঞ্চল: {region_pref}")

    try:
        result = await core.do_login(uid, pw, region_pref)
    except Exception as exc:
        log("ERROR", f"লগইন সমস্যা: {exc}")
        return

    if not result:
        log("ERROR", "লগইন ব্যর্থ হয়েছে।")
        await asyncio.sleep(10)
        return

    bot_core.bot_uid = result["bot_uid"]
    bot_core.ToKen = result["token"]
    bot_core.region = result["region"]

    key = result["key"]
    iv = result["iv"]
    timestamp = result["timestamp"]
    online_ip = result["online_ip"]
    online_port = result["online_port"]
    chat_ip = result["chat_ip"]
    chat_port = result["chat_port"]
    acc_name = result["account_name"]
    clan_id = result.get("clan_id")
    clan_data = result.get("clan_data")

    os.system("clear")
    reset = "\033[0m"
    cyan = "\033[1;36m"
    green = "\033[1;32m"
    purple = "\033[1;35m"

    print(purple + "╔" + "═" * 58 + "╗" + reset)
    print(cyan + "SHIHAB X OFC" + reset)
    print(purple + "╚" + "═" * 58 + "╝" + reset)

    print_box(
        "ACCOUNT INFORMATION",
        [
            f"UID          : {result['bot_uid']}",
            f"NAME         : {acc_name}",
            f"REGION       : {result['region']}",
            f"CLAN ID      : {clan_id or 'None'}",
            f"CHAT SERVER  : {chat_ip}:{chat_port}",
            f"GAME SERVER  : {online_ip}:{online_port}",
        ],
        green,
    )

    print_box(
        "BOT STATUS",
        [
            "LOGIN SUCCESSFUL",
            "TCP CONNECTION INITIALIZING",
            "VOICE BRIDGE READY",
        ],
        purple,
    )

    log("INFO", "অথেনটিকেশন টোকেন তৈরি করা হচ্ছে ...")
    chat_auth = create_auth_token_chat(int(result["bot_uid"]), result["token"], int(timestamp), key, iv)
    online_auth, _ = build_ob56_online_auth(int(result["bot_uid"]), result["token"], int(timestamp), key, iv)
    log("OK", "অথেনটিকেশন টোকেন তৈরি হয়েছে।")

    ready_event = asyncio.Event()
    log("WAIT", "চ্যাট সার্ভারের সাথে সংযোগ স্থাপন করা হচ্ছে ...")
    t1 = asyncio.create_task(
        TcPChaT(
            chat_ip, chat_port, chat_auth, key, iv,
            ready_event, result["region"], clan_id=clan_id, clan_data=clan_data,
        )
    )
    await ready_event.wait()
    log("OK", "চ্যাট সার্ভার সংযোগ সফল হয়েছে।")

    await asyncio.sleep(1)
    log("WAIT", "অনলাইন সার্ভারের সাথে সংযোগ স্থাপন করা হচ্ছে ...")
    t2 = asyncio.create_task(TcPOnLine(online_ip, online_port, key, iv, online_auth))

    print()
    print("═" * 70)
    print(render("TCP STARTING", colors=["green", "white"], align="center"))
    print("═" * 70)
    print_line("Owner", "—͞SHIHAB X OFC友")
    print_line("Region", result["region"])
    print_line("Bot UID", result["bot_uid"])
    print_line("Name", acc_name)
    print_line("Clan", str(clan_id) if clan_id else "None")
    print_line("Status", "\033[1;33m● TCP CONNECTED ✅— SERVER ACCEPTANCE CONFIRMED\033[0m")
    print("═" * 70)

    await asyncio.gather(t1, t2)


async def supervisor_loop() -> None:
    attempt = 0
    while True:
        attempt += 1
        try:
            log("BOT", f"সেশন #{attempt} শুরু হচ্ছে")
            await asyncio.wait_for(run_main_session(), timeout=SESSION_TIMEOUT_SECONDS)
        except asyncio.TimeoutError:
            log("WARN", "সেশন শেষ হয়েছে। পুনরায় চালু হচ্ছে ...")
            await asyncio.sleep(3)
        except asyncio.CancelledError:
            break
        except Exception as exc:
            log("ERROR", f"সমস্যা: {exc}")
            await asyncio.sleep(5)


if __name__ == "__main__":
    global manager, main_loop
    main_loop = asyncio.new_event_loop()
    asyncio.set_event_loop(main_loop)
    manager = AccountManager("accounts.txt")

    if manager.bots:
        main_loop.run_until_complete(manager.start_all())
        threading.Thread(target=start_flask, daemon=True).start()

    try:
        main_loop.run_until_complete(supervisor_loop())
    except KeyboardInterrupt:
        print("\nবট বন্ধ করা হয়েছে।")