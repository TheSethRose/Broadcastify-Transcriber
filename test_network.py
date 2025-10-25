import subprocess
import threading

print("No torch imports...")
print("✓ Ready")

def test_ytdlp():
    print("[Worker] Running yt-dlp in subprocess...")
    cmd = ["yt-dlp", "-f", "best[acodec=aac]", "-g", "https://www.broadcastify.com/webPlayer/31880"]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
    
    if result.returncode == 0:
        print(f"[Worker] ✓ yt-dlp succeeded: {result.stdout[:50]}")
    else:
        print(f"[Worker] ✗ yt-dlp failed: {result.stderr[:200]}")

print("Starting worker thread...")
thread = threading.Thread(target=test_ytdlp, daemon=False)
thread.start()
thread.join()
print("Done")
