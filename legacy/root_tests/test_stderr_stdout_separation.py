#!/usr/bin/env python3
"""Debug: Check if stderr is being mixed with stdout.

The wrapper outputs both:
- Logging to stderr: "[wrapper] Frame 0: 160x120"
- Binary frames to stdout

If these are getting mixed up, the reader will see garbage.
"""

import subprocess
import struct
import sys
import select
from pathlib import Path

WRAPPER_PATH = Path.home() / "porch-patrol" / "depth_wrapper"

if not WRAPPER_PATH.exists():
    print(f"Error: {WRAPPER_PATH} not found")
    sys.exit(1)

print(f"Starting wrapper from {WRAPPER_PATH}")
print("Using select() to read independently from stdout/stderr")
print()

# Start wrapper with separate pipes
proc = subprocess.Popen(
    [str(WRAPPER_PATH)],
    stdout=subprocess.PIPE,
    stderr=subprocess.PIPE,
    bufsize=0,  # Unbuffered
)

print("Reading for 5 seconds, showing what comes from stdout vs stderr...")
print()
print("=" * 70)

import time
start_time = time.time()
stdout_bytes = b""
stderr_text = ""

try:
    while time.time() - start_time < 5:
        # Use select to see what's available
        ready_to_read, _, _ = select.select([proc.stdout, proc.stderr], [], [], 0.1)

        for stream in ready_to_read:
            if stream == proc.stdout:
                chunk = proc.stdout.read(1024)
                if chunk:
                    stdout_bytes += chunk
                    print(f"[STDOUT] {len(chunk)} bytes")
                    # Show first 100 bytes in hex
                    if len(stdout_bytes) <= 100:
                        hex_str = " ".join(f"{b:02x}" for b in stdout_bytes[-len(chunk):])
                        print(f"         Hex: {hex_str}")

            elif stream == proc.stderr:
                chunk = proc.stderr.read(1024)
                if chunk:
                    text = chunk.decode('utf-8', errors='replace')
                    stderr_text += text
                    print(f"[STDERR] {text.rstrip()}")

        if proc.poll() is not None:
            print("Process exited")
            break

except KeyboardInterrupt:
    pass

finally:
    proc.terminate()
    proc.wait()

print()
print("=" * 70)
print()
print(f"Total stdout bytes: {len(stdout_bytes)}")
print(f"Total stderr text: {len(stderr_text)} chars")
print()

if stdout_bytes:
    print("First 100 stdout bytes (hex):")
    print(" ".join(f"{b:02x}" for b in stdout_bytes[:100]))
    print()

    if len(stdout_bytes) >= 24:
        print("Trying to parse as frame header:")
        marker = struct.unpack("<I", stdout_bytes[0:4])[0]
        print(f"  Marker: 0x{marker:08x}", "✓" if marker == 0xdeadbeef else "✗ WRONG!")

        if marker == 0xdeadbeef:
            stream_type = struct.unpack("<I", stdout_bytes[4:8])[0]
            width = struct.unpack("<I", stdout_bytes[8:12])[0]
            height = struct.unpack("<I", stdout_bytes[12:16])[0]
            size = struct.unpack("<I", stdout_bytes[16:20])[0]
            print(f"  Stream: {stream_type}, Width: {width}, Height: {height}, Size: {size}")
