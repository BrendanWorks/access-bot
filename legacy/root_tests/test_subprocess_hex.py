#!/usr/bin/env python3
"""Debug script: Read subprocess output and show hex dump.

This isolates the subprocess reading from DepthCamera's threading logic
to see if the wrapper binary is actually producing correct output when
read via a simple subprocess pipe.
"""

import subprocess
import struct
import sys
from pathlib import Path

WRAPPER_PATH = Path.home() / "porch-patrol" / "depth_wrapper"

if not WRAPPER_PATH.exists():
    print(f"Error: {WRAPPER_PATH} not found")
    sys.exit(1)

print(f"Starting wrapper from {WRAPPER_PATH}")
print()

# Start wrapper with pipe
proc = subprocess.Popen(
    [str(WRAPPER_PATH)],
    stdout=subprocess.PIPE,
    stderr=subprocess.PIPE,
    bufsize=0,  # Unbuffered
)

print("Reading first 300 bytes from stdout (hex dump):")
print()

try:
    raw = proc.stdout.read(300)

    # Show in xxd-like format
    print("Offset  Hex dump (16 bytes per line)")
    print("-" * 70)
    for i in range(0, len(raw), 16):
        chunk = raw[i:i+16]
        hex_part = " ".join(f"{b:02x}" for b in chunk)
        ascii_part = "".join(chr(b) if 32 <= b < 127 else "." for b in chunk)
        print(f"{i:06x}  {hex_part:<48}  {ascii_part}")

    print()
    print(f"Total bytes read: {len(raw)}")
    print()

    # Try to parse first frame manually
    if len(raw) >= 24:
        print("Parsing first frame header:")
        marker = struct.unpack("<I", raw[0:4])[0]
        stream_type = struct.unpack("<I", raw[4:8])[0]
        width = struct.unpack("<I", raw[8:12])[0]
        height = struct.unpack("<I", raw[12:16])[0]
        size = struct.unpack("<I", raw[16:20])[0]
        crc32 = struct.unpack("<I", raw[20:24])[0]

        print(f"  Marker: 0x{marker:08x} (expected 0xdeadbeef)")
        print(f"  Stream type: {stream_type} (0=depth, 1=rgb)")
        print(f"  Width: {width}")
        print(f"  Height: {height}")
        print(f"  Data size: {size} bytes")
        print(f"  CRC32: 0x{crc32:08x}")

        if marker == 0xdeadbeef:
            print("  ✓ Valid header!")
        else:
            print("  ✗ INVALID MARKER!")
            # Try to find valid marker
            print()
            print("Searching for 0xdeadbeef marker in first 300 bytes:")
            for i in range(0, len(raw)-3):
                val = struct.unpack("<I", raw[i:i+4])[0]
                if val == 0xdeadbeef:
                    print(f"  Found at offset {i}: {i:06x}")
                    if i + 24 <= len(raw):
                        stream_type = struct.unpack("<I", raw[i+4:i+8])[0]
                        width = struct.unpack("<I", raw[i+8:i+12])[0]
                        height = struct.unpack("<I", raw[i+12:i+16])[0]
                        size = struct.unpack("<I", raw[i+16:i+20])[0]
                        print(f"    → Width: {width}, Height: {height}, Size: {size}")

finally:
    proc.terminate()
    proc.wait()
