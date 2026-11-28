#!/usr/bin/env python3
"""Mint a PhoneBox pairing QR that only offers the tailnet address.

The agent enumerates every local interface and hands the phone up to ~8
candidates (docker bridges, the Falcon netns) before it ever reaches the
tailnet address, so the phone runs out of tries and reports "could not
reach". We rewrite the h= parameter to the tailnet address only and draw
the QR ourselves.

Usage: pair.py --hosts 100.64.0.5,fd7a:115c:a1e0::5  (tailnet addresses only)
"""
import argparse
import datetime
import json
import urllib.request

import segno

AGENT = "http://127.0.0.1:8765"
DEFAULT_OUT = "phonebox-pair.png"


def mint(hosts: str, out: str) -> dict:
    req = urllib.request.Request(f"{AGENT}/api/pair/start", method="POST")
    d = json.load(urllib.request.urlopen(req, timeout=20))

    base, _, frag = d["link"].partition("#")
    params = {}
    for kv in frag.split("&"):
        k, _, v = kv.partition("=")
        params[k] = v
    params["h"] = hosts
    link = base + "#" + "&".join(f"{k}={v}" for k, v in params.items())

    segno.make(link, error="m").save(out, scale=12, border=3, dark="black", light="white")

    return {
        "check": d["check"],
        "expires": datetime.datetime.fromtimestamp(d["expiresAt"] / 1000).strftime("%H:%M"),
        "hosts": hosts,
        "link": link,
        "png": out,
        "port": params.get("port"),
        "pc": params.get("pc"),
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--hosts", required=True)
    ap.add_argument("--out", default=DEFAULT_OUT)
    a = ap.parse_args()
    r = mint(a.hosts, a.out)
    for k in ("pc", "port", "hosts", "check", "expires", "png", "link"):
        print(f"{k}: {r[k]}")