"""Minimalny klient rtl_tcp do esp-sdr-bridge (ESP32-S3 + ESP-SDR, ciagle IQ).

Uruchom mostek:  esp-sdr-bridge --port /dev/ttyACM0 --rtltcp 0.0.0.0:1234 --gain 60
Strumien rtl_tcp: uint8 I,Q na przemian, srodek 127.5.
"""
import socket
import struct
import time

import numpy as np


class RtlTcp:
    def __init__(self, host="127.0.0.1", port=1234, timeout=5.0):
        self.timeout = timeout
        self.s = socket.create_connection((host, port), timeout=timeout)
        hdr = self._recv(12)
        if hdr[:4] != b"RTL0":
            raise RuntimeError(f"nieoczekiwany naglowek rtl_tcp: {hdr!r}")
        self.tuner, self.ngains = struct.unpack(">II", hdr[4:])

    def _recv(self, n):
        buf = bytearray()
        while len(buf) < n:
            chunk = self.s.recv(min(n - len(buf), 1 << 16))
            if not chunk:
                raise ConnectionError("rtl_tcp: polaczenie zamkniete")
            buf += chunk
        return bytes(buf)

    def _cmd(self, code, value):
        self.s.sendall(struct.pack(">BI", code, int(value) & 0xFFFFFFFF))

    # Standardowe komendy rtl_tcp (mostek moze nie obslugiwac wszystkich)
    def set_freq(self, hz):          self._cmd(0x01, hz)
    def set_sample_rate(self, sps):  self._cmd(0x02, sps)
    def set_gain_mode(self, manual): self._cmd(0x03, 1 if manual else 0)
    def set_gain(self, tenth_db):    self._cmd(0x04, tenth_db)
    def set_agc(self, on):           self._cmd(0x08, 1 if on else 0)

    def read_u8(self, nsamp):
        """Surowe bajty: 2*nsamp wartosci uint8 (I,Q,I,Q,...)."""
        return np.frombuffer(self._recv(2 * nsamp), np.uint8)

    @staticmethod
    def u8_to_iq(u):
        f = (u.astype(np.float32) - 127.5) / 127.5
        return (f[0::2] + 1j * f[1::2]).astype(np.complex64)

    def read(self, nsamp):
        return self.u8_to_iq(self.read_u8(nsamp))

    def flush(self, seconds):
        """Odrzuca dane z bufora (np. po przestrojeniu)."""
        self.s.setblocking(False)
        t0 = time.time()
        try:
            while time.time() - t0 < seconds:
                try:
                    if not self.s.recv(1 << 16):
                        break
                except BlockingIOError:
                    time.sleep(0.005)
        finally:
            self.s.setblocking(True)
            self.s.settimeout(self.timeout)

    def close(self):
        self.s.close()
