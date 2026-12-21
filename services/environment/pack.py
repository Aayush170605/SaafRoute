"""One simple file format for sending big arrays from Python to Go.

    8 bytes    which kind of file it is, for example SAAFMAP1
    4 bytes    length of the header
    header     JSON: facts, and the name, type and length of each array
    arrays     the raw numbers, one array after another

Go reads this straight into memory. There is no parsing, so it loads in milliseconds.
"""
import json

import numpy as np

MAP, COSTS = b"SAAFMAP1", b"SAAFCST1"
TYPES = {"i4": "<i4", "f4": "<f4", "u1": "u1"}


def pack(kind, facts, arrays):
    listed, body = [], []
    for name, values in arrays.items():
        code = np.asarray(values).dtype.str.lstrip("<|=")
        if code not in TYPES:
            raise ValueError(f"{name} has type {code}, which the format doesn't support")
        listed.append({"name": name, "type": code, "length": len(values)})
        body.append(np.asarray(values).astype(TYPES[code]).tobytes())
    header = json.dumps({**facts, "arrays": listed}).encode()
    return kind + len(header).to_bytes(4, "little") + header + b"".join(body)


def unpack(kind, data):
    if data[:8] != kind:
        raise ValueError(f"This is not a {kind.decode()} file")
    start = 12 + int.from_bytes(data[8:12], "little")
    facts, arrays = json.loads(data[12:start]), {}
    for item in facts.pop("arrays"):
        kind_code = np.dtype(TYPES[item["type"]])
        arrays[item["name"]] = np.frombuffer(data, kind_code, item["length"], start)
        start += item["length"] * kind_code.itemsize
    return facts, arrays
