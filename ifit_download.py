#!/usr/bin/env python3
import urllib.request
import urllib.parse
import json
import base64
import os
import sys
import argparse

# Production iFit API Credentials
CLIENT_ID = "3bfcb0a9e789c4da228ee46791559c9b254e8338"
CLIENT_SECRET = "f151474356c3952a741a0582aba6b35557fb4eab"

# Production Proxy Credentials (for Dual Auth if needed)
PROXY_CLIENT_ID = "415690f8db8565951f56ba1955221285c55b5c13"
PROXY_CLIENT_SECRET = "561ed9eaba5a37137757c567897e377c684712d7"

# LaunchDarkly Mobile Key
LD_KEY = "mob-0f62dc51-03af-4483-bec9-7b89f0863caf"

# Standard stable software numbers for each branch
STABLE_VALINOR_MODEL = "456738"  # Series 10/12/24 (Treadmill)
STABLE_WOLF_MODEL = "455988"     # Series 8 (Treadmill)

DEFAULT_SOFTWARE_NUMBER = "455988"
DEFAULT_CURRENT_VERSION = "VKX1_20241014"

def get_auth_header(include_proxy=False):
    """Generate Basic Authentication headers."""
    basic_bytes = f"{CLIENT_ID}:{CLIENT_SECRET}".encode('utf-8')
    basic_token = base64.b64encode(basic_bytes).decode('utf-8')
    
    if include_proxy:
        proxy_bytes = f"{PROXY_CLIENT_ID}:{PROXY_CLIENT_SECRET}".encode('utf-8')
        proxy_token = base64.b64encode(proxy_bytes).decode('utf-8')
        return f"Basic {basic_token}, Basic {proxy_token}"
    
    return f"Basic {basic_token}"

def download_file(url, output_path):
    """Download a file from a URL to a local destination."""
    try:
        resolved_dir = os.path.dirname(output_path)
        if resolved_dir:
            os.makedirs(resolved_dir, exist_ok=True)
            
        print(f"    [-] Downloading: {url} -> {output_path}...")
        urllib.request.urlretrieve(url, output_path)
        print(f"    [+] Successfully downloaded!")
        return True
    except Exception as e:
        print(f"    [x] Failed to download file: {e}")
        return False

def handle_updates(args):
    """Download iFit APK updates."""
    # Resolve software_number prioritizing the --software-number optional flag
    software_number = args.opt_software_number if args.opt_software_number else args.software_number
    if not software_number:
        software_number = DEFAULT_SOFTWARE_NUMBER
        
    # Determine output folder
    out_dir = args.out if args.out else f"./out/{software_number}/updates"
    
    ld_query_model = software_number
    if args.branch == "valinor":
        print("[*] Override: Forcing retrieval of the modern 'valinor' micro-apps suite.")
        ld_query_model = STABLE_VALINOR_MODEL
    elif args.branch == "wolf":
        print("[*] Override: Forcing retrieval of the transitional 'wolf' hybrid suite.")
        ld_query_model = STABLE_WOLF_MODEL

    print(f"[*] Targeting software model: {software_number} (Evaluating via: {ld_query_model})")
    print("[*] Step 1: Querying LaunchDarkly for active release versions...")
    
    user_obj = {
        "key": "48e239e3-e6f9-442e-9e28-c1ec2e356943",
        "custom": {
            "softwareNumber": str(ld_query_model),
            "machineType": "TREADMILL",
            "isInDemoMode": "false",
            "isPremiumUser": "false"
        }
    }
    
    try:
        user_json = json.dumps(user_obj)
        user_b64 = base64.urlsafe_b64encode(user_json.encode('utf-8')).decode('utf-8').replace("=", "")
        
        ld_url = f"https://clientsdk.launchdarkly.com/msdk/evalx/users/{user_b64}"
        ld_req = urllib.request.Request(ld_url)
        ld_req.add_header('Authorization', LD_KEY)
        ld_req.add_header('User-Agent', 'iFit Eru Client')
        
        with urllib.request.urlopen(ld_req) as ld_res:
            ld_data = json.loads(ld_res.read().decode('utf-8'))
            
        fellowship_flag = ld_data.get("fellowship", {})
        fellowship_val = fellowship_flag.get("value", {})
        
        # Check both the modern "valinor" (micro-apps) and transitional "wolf" branches
        branch = None
        apps = {}
        if "valinor" in fellowship_val:
            branch = "valinor (modern micro-apps)"
            apps = fellowship_val.get("valinor", {}).get("apps", {})
        elif "wolf" in fellowship_val:
            branch = "wolf (transitional hybrid)"
            apps = fellowship_val.get("wolf", {}).get("apps", {})
            
        if not apps:
            print("[-] Error: 'fellowship' release configuration was not found on this branch in LaunchDarkly.")
            return
            
        print(f"[+] LaunchDarkly release versions retrieved successfully for branch: {branch}!")
        print("    " + ", ".join([f"{pkg}:{ver}" for pkg, ver in apps.items()]))
        
    except Exception as e:
        print(f"[x] Failed to query LaunchDarkly: {e}")
        return

    print("\n[*] Step 2: Querying iFit Gateway API to resolve secure CDN download URLs...")
    versions_param = ",".join([f"{pkg}:{ver}" for pkg, ver in apps.items()])
    query = urllib.parse.urlencode({"versions": versions_param})
    
    gateway_url = f"https://gateway.ifit.com/wolf-updates/get-update-version/apps?{query}"
    gateway_req = urllib.request.Request(gateway_url)
    gateway_req.add_header('Authorization', get_auth_header())
    gateway_req.add_header('User-Agent', 'Shire')
    
    try:
        with urllib.request.urlopen(gateway_req) as gw_res:
            gateway_data = json.loads(gw_res.read().decode('utf-8'))
            
        updates = gateway_data.get("apps", {}).get("updates", [])
        print(f"[+] Found {len(updates)} applications in release branch:")
        
        if not updates:
            print("[-] No resolved CDN download URLs returned from iFit Gateway.")
            return
            
        # Download the APKs
        for app in updates:
            fqn = app.get("fqn")
            version = app.get("version")
            download_url = app.get("url")
            
            print(f"\n    App      : {fqn}")
            print(f"    Version  : {version}")
            print(f"    CDN URL  : {download_url}")
            
            filename = os.path.join(out_dir, f"{fqn}-{version}.apk")
            download_file(download_url, filename)
            
        print(f"\n[+] All application updates downloaded. Saved in: {os.path.abspath(out_dir)}")
        
    except Exception as e:
        print(f"[x] Failed to resolve update versions on iFit Gateway: {e}")

def handle_firmware(args):
    """Download Android OS firmware updates."""
    current_version = args.current_version
    # Firmware uses the standard --software-number optional flag dest
    software_number = args.software_number
    
    # Determine output folder
    out_dir = args.out if args.out else f"./out/{software_number}/firmware"
    
    print(f"[*] Checking for available firmware updates starting from: {current_version}...")

    url = f"https://api.ifit.com/v1/android_firmware_update/{current_version}"
    req = urllib.request.Request(url)
    req.add_header('Authorization', get_auth_header())
    req.add_header('User-Agent', 'Shire')

    try:
        with urllib.request.urlopen(req) as response:
            if response.getcode() == 200:
                data = json.loads(response.read().decode('utf-8'))
                
                name = data.get("name")
                new_version = data.get("update_version")
                download_url = data.get("url")
                
                print(f"[+] Update Found!")
                print(f"    Name        : {name}")
                print(f"    From Version: {current_version}")
                print(f"    To Version  : {new_version}")
                print(f"    Download URL: {download_url}")
                
                filename = os.path.join(out_dir, f"update_{current_version}_to_{new_version}.zip")
                download_file(download_url, filename)
                print(f"\n[+] Firmware updates downloaded. Saved in: {os.path.abspath(out_dir)}")
            else:
                print(f"[-] Server returned unexpected status: {response.getcode()}")
    except urllib.error.HTTPError as e:
        if e.code == 404:
            print(f"[-] No updates found (HTTP 404).")
            print(f"    This indicates that version '{current_version}' is currently the latest active OS version in iFit's release database.")
        else:
            print(f"[x] HTTP Error: {e.code} - {e.reason}")
    except Exception as e:
        print(f"[x] Connection Error: {e}")

def handle_brainboard(args):
    """Download Brainboard controller updates."""
    # Resolve software_number prioritizing the --software-number optional flag
    software_number = args.opt_software_number if args.opt_software_number else args.software_number
    if not software_number:
        software_number = DEFAULT_SOFTWARE_NUMBER
        
    # Determine output folder
    out_dir = args.out if args.out else f"./out/{software_number}/brainboard"
    
    print(f"[*] Checking for available brainboard updates for model: {software_number}...")

    url = f"https://api.ifit.com/v1/brainboard-updates/{software_number}"
    req = urllib.request.Request(url)
    req.add_header('Authorization', get_auth_header())
    req.add_header('User-Agent', 'Shire')

    try:
        with urllib.request.urlopen(req) as response:
            if response.getcode() == 200:
                data = json.loads(response.read().decode('utf-8'))
                
                name = data.get("name")
                version = data.get("version")
                download_url = data.get("url")
                
                print(f"[+] Brainboard Update Found!")
                print(f"    Name        : {name}")
                print(f"    Version     : {version}")
                print(f"    Download URL: {download_url}")
                
                # Resolve safe filename
                resolved_filename = download_url.split("/")[-1]
                if not resolved_filename:
                    resolved_filename = f"brainboard_{software_number}_{version}.bin"
                    
                filename = os.path.join(out_dir, resolved_filename)
                download_file(download_url, filename)
                print(f"\n[+] Brainboard updates downloaded. Saved in: {os.path.abspath(out_dir)}")
            else:
                print(f"[-] Server returned unexpected status: {response.getcode()}")
    except urllib.error.HTTPError as e:
        if e.code == 404:
            print(f"[-] No active brainboard updates found (HTTP 404).")
            print(f"    This indicates that software model '{software_number}' is up-to-date or has no active brainboard firmware packages mapped on the server.")
        else:
            print(f"[x] HTTP Error: {e.code} - {e.reason}")
    except Exception as e:
        print(f"[x] Connection Error: {e}")

def main():
    parser = argparse.ArgumentParser(description="Unified iFit Update and Firmware Sideload Downloader")
    subparsers = parser.add_subparsers(dest="command", required=True, help="Available subcommands")

    # Updates subcommand
    updates_parser = subparsers.add_parser("updates", help="Download iFit application APK updates")
    updates_parser.add_argument("software_number", nargs="?", default=None, help="Treadmill software/model number")
    updates_parser.add_argument("--software-number", dest="opt_software_number", help="Treadmill software/model number (alternative syntax)")
    updates_parser.add_argument("--branch", choices=["valinor", "wolf"], help="Force specific release branch (valinor = micro-apps, wolf = transitional hybrid)")
    updates_parser.add_argument("--out", help="Override standard output directory")

    # Firmware subcommand
    firmware_parser = subparsers.add_parser("firmware", help="Download Android OS system updates")
    firmware_parser.add_argument("current_version", nargs="?", default=DEFAULT_CURRENT_VERSION, help="Current incremental OS build version")
    firmware_parser.add_argument("--software-number", default=DEFAULT_SOFTWARE_NUMBER, help="Associated treadmill software/model number (for out folder mapping)")
    firmware_parser.add_argument("--out", help="Override standard output directory")

    # Brainboard subcommand
    brainboard_parser = subparsers.add_parser("brainboard", help="Download brainboard controller firmware updates")
    brainboard_parser.add_argument("software_number", nargs="?", default=None, help="Treadmill software/model number")
    brainboard_parser.add_argument("--software-number", dest="opt_software_number", help="Treadmill software/model number (alternative syntax)")
    brainboard_parser.add_argument("--out", help="Override standard output directory")

    args = parser.parse_args()

    if args.command == "updates":
        handle_updates(args)
    elif args.command == "firmware":
        handle_firmware(args)
    elif args.command == "brainboard":
        handle_brainboard(args)

if __name__ == "__main__":
    main()
