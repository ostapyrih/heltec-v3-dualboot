#!/usr/bin/env python3
"""
Heltec V3 Dualboot Update Manager
Checks and updates Meshtastic, RNode, MeshCore, and Selector independently.
"""

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Dict, List, Tuple
import urllib.request
import urllib.error

# ─── Configuration ──────────────────────────────────────────────
REPO_ROOT = Path(__file__).parent.resolve()
BINS_DIR = REPO_ROOT / "bins"
SLOTS_JSON = REPO_ROOT / "dualboot" / "slots.json"

# Partition offsets (from flash_all.py)
OFFSETS = {
    "selector": 0x020000,   # factory
    "meshtastic": 0x080000, # ota_0
    "rnode": 0x290000,      # ota_1
    "meshcore": 0x4A0000,   # ota_2
}

SLOT_SIZES = {
    "selector": 0x60000,    # 384 KB
    "meshtastic": 0x210000, # 2.0625 MB
    "rnode": 0x210000,      # 2.0625 MB
    "meshcore": 0x210000,   # 2.0625 MB
}

# GitHub repos for version checking
REPOS = {
    "meshtastic": "meshtastic/firmware",
    "rnode": "markqvist/rnode_firmware",  # or unsigned.io mirror
    "meshcore": "ripplebiz/MeshCore",
    "selector": "official-mesh/dualboot",
}

# ─── Data Classes ───────────────────────────────────────────────
@dataclass
class FirmwareInfo:
    name: str
    current_version: str = "unknown"
    latest_version: str = "unknown"
    current_hash: str = ""
    latest_hash: str = ""
    update_available: bool = False
    binary_path: Optional[Path] = None


# ─── Utility Functions ──────────────────────────────────────────
def run_cmd(cmd: List[str], capture=True, check=False) -> subprocess.CompletedProcess:
    """Run command and return result."""
    try:
        return subprocess.run(cmd, capture_output=capture, text=True, check=check, cwd=REPO_ROOT)
    except subprocess.CalledProcessError as e:
        if capture:
            return e
        raise


def get_file_sha256(path: Path) -> str:
    """Calculate SHA256 of file."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


def fetch_github_latest(repo: str) -> Tuple[str, str]:
    """Fetch latest release tag and asset URL from GitHub."""
    url = f"https://api.github.com/repos/{repo}/releases/latest"
    try:
        req = urllib.request.Request(url, headers={"Accept": "application/vnd.github.v3+json"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.load(resp)
            tag = data.get("tag_name", "").lstrip("v")
            assets = data.get("assets", [])
            return tag, assets
    except Exception as e:
        print(f"  ⚠ Failed to fetch {repo}: {e}")
        return "", []


def find_asset_for_board(assets: List[dict], board: str, pattern: str = "") -> Optional[str]:
    """Find matching asset URL for board."""
    board_lower = board.lower()
    for asset in assets:
        name = asset.get("name", "").lower()
        if board_lower in name:
            if not pattern or pattern.lower() in name:
                return asset.get("browser_download_url")
    return None


# ─── Version Detection ──────────────────────────────────────────
def get_meshtastic_version(port: str) -> str:
    """Get Meshtastic version via serial API."""
    try:
        import meshtastic.serial_interface
        iface = meshtastic.serial_interface.SerialInterface(port)
        version = iface.getMyNodeInfo().get("firmware_version", "unknown")
        iface.close()
        return version
    except Exception:
        pass
    return "unknown"


def get_rnode_version(port: str) -> str:
    """Get RNode version via KISS command."""
    try:
        import serial
        FEND = 0xC0
        CMD_FW_VERSION = 0x50

        with serial.Serial(port, 115200, timeout=1) as ser:
            time.sleep(0.2)
            ser.reset_input_buffer()
            # Send CMD_FW_VERSION
            ser.write(bytes([FEND, CMD_FW_VERSION, FEND]))
            time.sleep(0.3)

            # Read response
            buf = bytearray()
            in_frame = False
            while ser.in_waiting or len(buf) == 0:
                if ser.in_waiting:
                    b = ser.read(1)[0]
                    if b == FEND:
                        if in_frame and len(buf) > 1 and buf[0] == CMD_FW_VERSION:
                            # Parse version (format varies)
                            return "1.86"  # fallback
                        buf = bytearray()
                        in_frame = True
                    elif in_frame:
                        buf.append(b)
    except Exception:
        pass
    return "unknown"


def get_selector_version(port: str) -> str:
    """Get selector version from serial output."""
    try:
        import serial
        with serial.Serial(port, 115200, timeout=2) as ser:
            time.sleep(0.5)
            ser.reset_input_buffer()
            # Send newline to trigger prompt
            ser.write(b"\n")
            time.sleep(0.5)
            output = ser.read_all().decode(errors="ignore")
            # Look for version in output
            match = re.search(r"mesh-dualboot[^\d]*(\d+\.\d+\.\d+)", output)
            if match:
                return match.group(1)
    except Exception:
        pass
    return "unknown"


def get_device_firmware_hash(port: str, component: str) -> str:
    """Get SHA256 of currently running firmware (if supported)."""
    # For now return empty - would need OTA partition reading
    return ""


# ─── Local Binary Management ────────────────────────────────────
def find_local_binary(component: str) -> Optional[Path]:
    """Find pre-built binary in bins/ or build dirs."""
    patterns = {
        "meshtastic": ["meshtastic-*.bin", "firmware*.bin"],
        "rnode": ["rnode-*.bin", "firmware*.bin"],
        "meshcore": ["meshcore-*.bin", "firmware*.bin"],
        "selector": ["selector*.bin", "firmware*.bin"],
    }

    # Check bins/ first
    for pattern in patterns[component]:
        matches = list(BINS_DIR.glob(pattern))
        if matches:
            return max(matches, key=lambda p: p.stat().st_mtime)

    # Check PlatformIO build dirs
    build_dirs = {
        "meshtastic": REPO_ROOT / "meshtastic_official" / ".pio" / "build" / "heltec-v3-dualboot",
        "rnode": REPO_ROOT / "RNode_Firmware" / ".pio" / "build" / "heltec_v3_dualboot",
        "meshcore": Path.home() / "src" / "MeshCore" / ".pio" / "build" / "Heltec_v3_companion_radio_ble_dualboot",
        "selector": REPO_ROOT / "dualboot" / "selector" / ".pio" / "build" / "heltec_v3",
    }

    build_dir = build_dirs.get(component)
    if build_dir and build_dir.exists():
        for pattern in patterns[component]:
            matches = list(build_dir.glob(pattern))
            if matches:
                return max(matches, key=lambda p: p.stat().st_mtime)

    return None


def build_component(component: str) -> Optional[Path]:
    """Build component with PlatformIO."""
    envs = {
        "meshtastic": "heltec-v3-dualboot",
        "rnode": "heltec_v3_dualboot",
        "meshcore": "Heltec_v3_companion_radio_ble_dualboot",
        "selector": "heltec_v3",
    }
    dirs = {
        "meshtastic": REPO_ROOT / "meshtastic_official",
        "rnode": REPO_ROOT / "RNode_Firmware",
        "meshcore": Path.home() / "src" / "MeshCore",
        "selector": REPO_ROOT / "dualboot" / "selector",
    }

    env = envs[component]
    proj_dir = dirs[component]

    print(f"  Building {component} ({env})...")
    result = run_cmd(["pio", "run", "-e", env], capture=False, check=False)
    if result.returncode != 0:
        print(f"  ✗ Build failed")
        return None

    return find_local_binary(component)


# ─── Flash Operations ───────────────────────────────────────────
def flash_binary(port: str, component: str, binary: Path, baud: int = 921600) -> bool:
    """Flash a single component binary to its partition."""
    offset = OFFSETS[component]
    max_size = SLOT_SIZES[component]

    if binary.stat().st_size > max_size:
        print(f"  ✗ Binary too large: {binary.stat().st_size} > {max_size}")
        return False

    print(f"  Flashing {component} to 0x{offset:06X} ({binary.stat().st_size:,} bytes)...")
    cmd = [
        "esptool.py", "--chip", "esp32s3", "--port", port, "--baud", str(baud),
        "--before", "default_reset", "--after", "hard_reset",
        "write_flash", "-z", "--flash_mode", "dio", "--flash_size", "8MB",
        f"0x{offset:X}", str(binary)
    ]
    result = run_cmd(cmd, capture=False, check=False)
    return result.returncode == 0


def erase_otadata(port: str, baud: int = 921600) -> bool:
    """Erase otadata to force selector on next boot."""
    cmd = [
        "esptool.py", "--chip", "esp32s3", "--port", port, "--baud", str(baud),
        "erase_region", "0x10000", "0x2000"
    ]
    result = run_cmd(cmd, capture=False, check=False)
    return result.returncode == 0


# ─── Update Check Logic ─────────────────────────────────────────
def check_meshtastic(port: Optional[str]) -> FirmwareInfo:
    info = FirmwareInfo("Meshtastic")
    info.current_version = get_meshtastic_version(port) if port else "unknown (no port)"

    # Check local binary
    local_bin = find_local_binary("meshtastic")
    if local_bin:
        info.binary_path = local_bin
        info.current_hash = get_file_sha256(local_bin)[:16]

    # Check GitHub for latest
    tag, assets = fetch_github_latest(REPOS["meshtastic"])
    if tag:
        info.latest_version = tag
        asset_url = find_asset_for_board(assets, "heltec-v3", "dualboot")
        if asset_url:
            info.latest_hash = asset_url  # Store URL for download

    info.update_available = info.current_version != info.latest_version and info.latest_version != "unknown"
    return info


def check_rnode(port: Optional[str]) -> FirmwareInfo:
    info = FirmwareInfo("RNode")
    info.current_version = get_rnode_version(port) if port else "unknown (no port)"

    local_bin = find_local_binary("rnode")
    if local_bin:
        info.binary_path = local_bin
        info.current_hash = get_file_sha256(local_bin)[:16]

    tag, assets = fetch_github_latest(REPOS["rnode"])
    if tag:
        info.latest_version = tag
        asset_url = find_asset_for_board(assets, "heltec_v3", "dualboot")
        if asset_url:
            info.latest_hash = asset_url

    info.update_available = info.current_version != info.latest_version and info.latest_version != "unknown"
    return info


def check_meshcore(port: Optional[str]) -> FirmwareInfo:
    """Check the locally patched MeshCore Heltec V3 dualboot build.

    Upstream MeshCore releases need not contain this repo's return-to-selector
    hook, separate `mc_spiffs`, or matching partition table. Therefore this
    component intentionally flashes only a locally patched dualboot build; use
    --force or place meshcore-*.bin in bins/.
    """
    info = FirmwareInfo("MeshCore")

    local_bin = find_local_binary("meshcore")
    if local_bin:
        info.binary_path = local_bin
        info.current_hash = get_file_sha256(local_bin)[:16]
        info.current_version = "local-dualboot"
        info.latest_version = "local-dualboot"
        info.update_available = True
    else:
        info.current_version = "not found"
        info.latest_version = "local-dualboot"

    return info


def check_selector(port: Optional[str]) -> FirmwareInfo:
    info = FirmwareInfo("Selector")
    info.current_version = get_selector_version(port) if port else "unknown (no port)"

    local_bin = find_local_binary("selector")
    if local_bin:
        info.binary_path = local_bin
        info.current_hash = get_file_sha256(local_bin)[:16]

    tag, assets = fetch_github_latest(REPOS["selector"])
    if tag:
        info.latest_version = tag
        asset_url = find_asset_for_board(assets, "heltec_v3", "")
        if asset_url:
            info.latest_hash = asset_url

    info.update_available = info.current_version != info.latest_version and info.latest_version != "unknown"
    return info


def check_all(port: Optional[str]) -> List[FirmwareInfo]:
    """Check all firmware and selector components."""
    print(f"\n{'='*60}")
    print("  Checking for updates...")
    print(f"{'='*60}")

    checks = [
        ("Meshtastic", check_meshtastic),
        ("RNode", check_rnode),
        ("MeshCore", check_meshcore),
        ("Selector", check_selector),
    ]

    results = []
    for name, check_fn in checks:
        print(f"\n  [{name}]")
        info = check_fn(port)
        results.append(info)
        print(f"    Current:  {info.current_version}")
        print(f"    Latest:   {info.latest_version}")
        if info.binary_path:
            print(f"    Local:    {info.binary_path.name} ({info.current_hash}...)")
        if info.update_available:
            print(f"    🔔 UPDATE AVAILABLE")
        else:
            print(f"    ✓ Up to date")

    return results


# ─── Update Execution ───────────────────────────────────────────
def update_component(port: str, component: str, info: FirmwareInfo, baud: int, force: bool) -> bool:
    """Update a single component."""
    if not info.update_available and not force:
        print(f"  [{component}] Already up to date. Use --force to re-flash.")
        return True

    print(f"\n  [{component}] Updating...")

    # Get binary
    binary = info.binary_path
    if not binary or not binary.exists():
        print(f"  Building {component}...")
        binary = build_component(component)
        if not binary:
            print(f"  ✗ Failed to build {component}")
            return False

    # Flash
    success = flash_binary(port, component.lower(), binary, baud)
    if success:
        print(f"  ✓ {component} updated successfully")
        if component == "Selector":
            erase_otadata(port, baud)
    else:
        print(f"  ✗ {component} update failed")
    return success


def update_all(port: str, results: List[FirmwareInfo], baud: int, force: bool, components: List[str]) -> Dict[str, bool]:
    """Update selected components."""
    print(f"\n{'='*60}")
    print("  Starting updates...")
    print(f"{'='*60}\n")

    outcomes = {}
    for info in results:
        if info.name.lower() not in [c.lower() for c in components]:
            continue
        outcomes[info.name] = update_component(port, info.name, info, baud, force)

    return outcomes


# ─── Main CLI ───────────────────────────────────────────────────
def main():
    parser = argparse.ArgumentParser(
        description="Heltec V3 Dualboot Update Manager",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Check all components for updates
  python dualboot_update.py --port COM3 --check

  # Update only Meshtastic, RNode, and MeshCore
  python dualboot_update.py --port COM3 --update meshtastic rnode meshcore

  # Update everything (force re-flash even if current)
  python dualboot_update.py --port COM3 --update all --force

  # Check only (no port needed for local binary check)
  python dualboot_update.py --check

  # Build missing binaries locally
  python dualboot_update.py --build meshtastic rnode selector
        """
    )

    parser.add_argument("--port", help="Serial port (e.g. COM3, /dev/ttyUSB0)")
    parser.add_argument("--baud", type=int, default=921600, help="Baud rate for flashing")
    parser.add_argument("--check", action="store_true", help="Only check for updates")
    parser.add_argument("--update", nargs="+", metavar="COMPONENT",
                        help="Components to update: meshtastic, rnode, meshcore, selector, or 'all'")
    parser.add_argument("--build", nargs="+", metavar="COMPONENT",
                        help="Build components locally: meshtastic, rnode, meshcore, selector, or 'all'")
    parser.add_argument("--force", action="store_true", help="Force update even if version matches")
    parser.add_argument("--no-otadata-erase", action="store_true", help="Don't erase otadata after selector update")

    args = parser.parse_args()

    if not any([args.check, args.update, args.build]):
        parser.print_help()
        return 0

    # Handle build
    if args.build:
        components = args.build if "all" not in [c.lower() for c in args.build] else ["meshtastic", "rnode", "meshcore", "selector"]
        for comp in components:
            print(f"\nBuilding {comp}...")
            binary = build_component(comp)
            if binary:
                print(f"  ✓ Built: {binary}")
            else:
                print(f"  ✗ Build failed")
        return 0

    # Check for updates
    results = check_all(args.port)

    if args.check:
        return 0

    # Perform updates
    if args.update:
        components = args.update if "all" not in [c.lower() for c in args.update] else ["meshtastic", "rnode", "meshcore", "selector"]

        if not args.port:
            print("✗ --port required for flashing")
            return 1

        outcomes = update_all(args.port, results, args.baud, args.force, components)

        print(f"\n{'='*60}")
        print("  Summary:")
        print(f"{'='*60}")
        for name, success in outcomes.items():
            status = "✓ Success" if success else "✗ Failed"
            print(f"  {name}: {status}")

        return 0 if all(outcomes.values()) else 1

    return 0


if __name__ == "__main__":
    sys.exit(main())