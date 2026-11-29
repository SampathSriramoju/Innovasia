import zipfile
import subprocess
import os

aapt = r"C:\Users\Sampath Sriramoju\AppData\Local\Android\Sdk\build-tools\34.0.0\aapt.exe"

def inspect_apk(path):
    print(f"=== Inspecting {path} ===")
    if not os.path.exists(path):
        print("Does not exist!")
        return
    size = os.path.getsize(path)
    mtime = os.path.getmtime(path)
    print(f"Size: {size:,} bytes ({size / (1024*1024):.2f} MB)")
    if os.path.exists(aapt):
        res = subprocess.run([aapt, "dump", "badging", path], capture_output=True, text=True, errors="replace")
        for line in res.stdout.splitlines():
            if any(k in line.lower() for k in ["package:", "sdkversion:", "targetsdkversion:", "application-label:"]):
                print(" ", line)

inspect_apk("app-debug.apk")
inspect_apk(r"dist\offline-bundle\app-debug.apk")
