"""Loopback-only TouchOSC LogicPad client. No network listener until open()."""

from __future__ import annotations

import ctypes as c
import math
import re
import select
import socket
import struct
import subprocess
import threading
import time

NAME = b"FTMI LogicPad [iPad] (TouchOSC)"
HOST = "127.0.0.1"
LOCAL_ONLY = 0xFFFFFFFF
REGISTER = c.CFUNCTYPE(
    None, c.c_void_p, c.c_uint32, c.c_int32, c.c_char_p, c.c_char_p, c.c_char_p, c.c_void_p
)


def string(s):
    wire = s.encode("utf-8") + b"\0"
    return wire + b"\0" * (-len(wire) % 4)


def message(address, value=None):
    if value is None:
        return string(address) + string(",")
    if type(value) not in (float, int) or not 0 <= value <= 1:
        raise ValueError("Expected a finite normalized value.")
    return string(address) + string(",f") + struct.pack(">f", value)


def readstring(data, start):
    end = data.index(b"\0", start)
    if end - start > 4096:
        raise ValueError("Oversized string")
    return data[start:end].decode("utf8"), end // 4 * 4 + 4


def unpack(data, depth=0):
    """Decode single-value Logic messages and bounded bundles."""
    if depth > 5 or not data or len(data) % 4:
        raise ValueError("Invalid OSC framing")
    if data.startswith(b"#bundle\0"):
        if len(data) < 16:
            raise ValueError("Short OSC bundle")
        pos = 16
        while pos < len(data):
            (size,) = struct.unpack_from(">I", data, pos)
            pos += 4
            if not 0 < size <= len(data) - pos:
                raise ValueError("Bad bundle item length")
            yield from unpack(data[pos : pos + size], depth + 1)
            pos += size
        return
    address, pos = readstring(data, 0)
    tag, pos = readstring(data, pos)
    if not re.fullmatch(r"/[1-5]/[A-Za-z0-9#/+-]{1,60}", address):
        return
    if tag == ",s":
        value, pos = readstring(data, pos)
    elif tag in (",i", ",f"):
        (value,) = struct.unpack_from(">" + tag[1], data, pos)
        pos += 4
        if not math.isfinite(value):
            raise ValueError("Invalid number")
    else:
        return
    if pos != len(data):
        raise ValueError("Invalid value length")
    yield address, value


def endpoints(pid, receiver, port):
    """Check both ends of Logic's UDP link without enumerating other apps."""
    try:
        return _endpoints(pid, receiver, port)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError("Cannot verify the Logic socket.") from exc


def _endpoints(pid, receiver, port):
    output = subprocess.run(
        ["/usr/sbin/lsof", "-nP", "-a", "-p", str(pid), "-iUDP", "-Fn"],
        timeout=3,
        capture_output=True,
        check=False,
        text=True,
    ).stdout.splitlines()
    if f"p{pid}" not in output or not any(
        name in output for name in (f"n*:{port}", f"n{HOST}:{port}", f"n[::]:{port}")
    ):
        raise RuntimeError("The chosen OSC port does not belong to this Logic process.")
    peers = {
        int(m[1])
        for line in output
        if (m := re.fullmatch(r"n127\.0\.0\.1:(\d+)->127\.0\.0\.1:" + str(receiver), line))
    }
    if len(peers) > 1:
        raise RuntimeError("Ambiguous LogicPad feedback. Check for duplicate devices on this receiver port.")
    return peers


class LocalPad:
    def __init__(self, pid, receiver=17931, port=7000):
        self.pid, self.receiver, self.port = pid, receiver, port
        self.peer = None
        self._stop = threading.Event()
        self._wake = threading.Condition()
        self._values, self._sequence = {}, 0
        self._last = 0.0
        self.error = None
        self.registered = False
        self._thread = None
        self._socket = None

    def start(self):
        if self.receiver == self.port:
            raise ValueError("Use separate Logic and receiver ports.")
        endpoints(self.pid, self.receiver, self.port)
        self._socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            self._socket.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 524288)
            self._socket.bind((HOST, self.receiver))
            self._thread = threading.Thread(target=self._run, daemon=True, name="FTMI LogicPad")
            self._thread.start()
        except BaseException:
            self._socket.close()
            raise
        self._stop.wait(0.02)
        self.settle(0, 0.85)

    def _run(self):
        lib = c.CDLL(None)
        ref = c.c_void_p()

        @REGISTER
        def ready(_, flags, err, alias, kind, domain, context):
            if err or alias != NAME:
                self.error = "Unable to register this LogicPad name. Close any other FTMI receiver."
                self._stop.set()
            else:
                self.registered = True

        try:
            # DNSServiceFlagsNoAutoRename. Never advertise outside this machine.
            result = lib.DNSServiceRegister(
                c.byref(ref),
                8,
                c.c_uint32(LOCAL_ONLY),
                NAME,
                b"_osc._udp",
                b"local.",
                b"localhost.",
                socket.htons(self.receiver),
                0,
                None,
                ready,
                None,
            )
            if result:
                raise RuntimeError(f"Local Bonjour registration failed ({result}).")
            fd = lib.DNSServiceRefSockFD(ref)
            retry = 0.0
            while not self._stop.is_set():
                ready_fds = select.select([fd, self._socket], [], [], 0.08)[0]
                if fd in ready_fds and lib.DNSServiceProcessResult(ref):
                    raise RuntimeError("Bonjour disconnected.")
                if self._socket not in ready_fds:
                    continue
                packet, (ip, source) = self._socket.recvfrom(65535)
                if ip != HOST:
                    continue
                if self.peer is None and time.monotonic() >= retry:
                    retry = time.monotonic() + 0.5
                    if source in endpoints(self.pid, self.receiver, self.port):
                        self.peer = source
                if source != self.peer:
                    continue
                try:
                    decoded = list(unpack(packet))
                except (ValueError, struct.error):
                    continue
                with self._wake:
                    for key, value in decoded:
                        if key not in self._values and len(self._values) >= 1024:
                            continue
                        self._sequence += 1
                        self._last = time.monotonic()
                        self._values[key] = (value, self._sequence, self._last)
                    self._wake.notify_all()
        except Exception as exc:
            self.error = str(exc)
        finally:
            if ref.value:
                lib.DNSServiceRefDeallocate(ref)
            self.registered = False
            self._stop.set()
            with self._wake:
                self._wake.notify_all()

    def snapshot(self):
        with self._wake:
            return dict(self._values)

    def validate(self):
        if self.error or self._stop.is_set() or not self.registered:
            raise RuntimeError(self.error or "LogicPad is offline.")
        if self.peer is None or self.peer not in endpoints(self.pid, self.receiver, self.port):
            raise RuntimeError("No matching Logic feedback link. Close and reopen the pad.")

    def send(self, key, value=None):
        with self._wake:
            seq = self._sequence
            self._socket.sendto(message(key, value), (HOST, self.port))
            return seq

    def settle(self, seq, timeout=0.85, key=None):
        """Wait for a specific echo or initial page burst. Never resend."""
        end = time.monotonic() + timeout
        with self._wake:
            while not self._stop.is_set():
                now = time.monotonic()
                updated = self._values.get(key, (None, 0))[1] if key else self._sequence
                if updated > seq and (now - self._last >= 0.075 or (key and end - now < timeout - 0.18)):
                    break
                if now >= end:
                    break
                self._wake.wait(min(end - now, 0.04))

    def close(self):
        self._stop.set()
        if self._thread:
            self._thread.join(4)
        if self._socket:
            self._socket.close()
