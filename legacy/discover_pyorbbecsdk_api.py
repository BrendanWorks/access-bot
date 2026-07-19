#!/usr/bin/env python3
"""Discover the actual pyorbbecsdk API for device enumeration.

This script will run on Jetson and tell us the correct methods to use.
"""

import sys

try:
    import pyorbbecsdk as ob
    print("✓ pyorbbecsdk imported successfully")
    print(f"  Module location: {ob.__file__}")
except ImportError as e:
    print(f"✗ Failed to import pyorbbecsdk: {e}")
    sys.exit(1)

# Test 1: Create Context
print("\n--- Test 1: Create Context ---")
try:
    ctx = ob.Context()
    print("✓ Context() created")
except Exception as e:
    print(f"✗ Failed to create Context: {e}")
    sys.exit(1)

# Test 2: Query devices
print("\n--- Test 2: Query Devices ---")
try:
    devices = ctx.query_devices()
    print(f"✓ ctx.query_devices() returned: {type(devices)}")
    print(f"  Type name: {type(devices).__name__}")
except Exception as e:
    print(f"✗ Failed to query devices: {e}")
    sys.exit(1)

# Test 3: Inspect DeviceList methods
print("\n--- Test 3: DeviceList Methods ---")
all_methods = [x for x in dir(devices) if not x.startswith('_')]
print(f"Available methods: {all_methods}")

# Test 4: Try common enumeration patterns
print("\n--- Test 4: Device Enumeration Patterns ---")

# Try iteration
print("  Trying: for device in devices:")
try:
    count = 0
    for device in devices:
        print(f"    ✓ Device {count}: {type(device).__name__}")
        count += 1
    if count == 0:
        print("    (No devices found via iteration)")
except TypeError as e:
    print(f"    ✗ Not iterable: {e}")
except Exception as e:
    print(f"    ✗ Error: {e}")

# Try indexing
print("  Trying: devices[0]")
try:
    device = devices[0]
    print(f"    ✓ Got device: {type(device).__name__}")
except TypeError as e:
    print(f"    ✗ Not indexable: {e}")
except Exception as e:
    print(f"    ✗ Error: {e}")

# Try get_device_by_index
print("  Trying: devices.get_device_by_index(0)")
try:
    device = devices.get_device_by_index(0)
    print(f"    ✓ Got device: {type(device).__name__}")
except AttributeError as e:
    print(f"    ✗ Method doesn't exist: {e}")
except Exception as e:
    print(f"    ✗ Error: {e}")

# Try get_device_count
print("  Trying: devices.get_device_count()")
try:
    count = devices.get_device_count()
    print(f"    ✓ Device count: {count}")
except AttributeError as e:
    print(f"    ✗ Method doesn't exist: {e}")
except Exception as e:
    print(f"    ✗ Error: {e}")

# Test 5: If we can iterate, get device info
print("\n--- Test 5: Device Details ---")
try:
    for i, device in enumerate(devices):
        print(f"  Device {i}:")
        dev_methods = [x for x in dir(device) if not x.startswith('_')]
        if 'get_device_info' in dev_methods:
            try:
                info = device.get_device_info()
                print(f"    ✓ Device info: {info}")
            except:
                pass

        # List useful methods
        useful = [m for m in dev_methods if 'stream' in m.lower() or 'config' in m.lower() or 'depth' in m.lower()]
        if useful:
            print(f"    Relevant methods: {useful}")

except Exception as e:
    print(f"  Could not inspect device details: {e}")

print("\n--- SUMMARY ---")
print("If this script succeeds, copy the working pattern to bot/depth_camera.py")
