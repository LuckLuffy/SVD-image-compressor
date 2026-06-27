"""
=============================================================================
SVD/QR Image Compression System — One-click Launcher
=============================================================================

This script starts both the backend (FastAPI) and frontend (Vite) services
simultaneously, then opens the browser to the frontend URL.

Usage:
    python run.py

What it does:
    1. Spawns backend:  cd backend && python main.py   → http://localhost:8000
    2. Spawns frontend: cd frontend && npm run dev      → http://localhost:5173
    3. Waits 2 seconds for services to start
    4. Opens browser to http://localhost:5173
    5. Waits for user to press Ctrl+C, then gracefully stops both services

Why Python instead of shell script?
    - Cross-platform compatibility (Windows/Linux/macOS)
    - No encoding issues with Chinese characters
    - Easy to extend with error handling and health checks in the future
=============================================================================
"""
import subprocess
import sys
import os
import time
import webbrowser
import signal


# ---- Path configuration ----
# BASE_DIR is the directory containing this script (project root)
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
BACKEND_DIR = os.path.join(BASE_DIR, "backend")
FRONTEND_DIR = os.path.join(BASE_DIR, "frontend")

# Keep track of child processes for cleanup
processes: list[subprocess.Popen] = []


def main():
    """
    Main entry point — start services, open browser, wait for shutdown.
    """
    print("=" * 50)
    print("  SVD/QR Image Compression System")
    print("=" * 50)
    print()

    # ---- Step 1: Start backend ----
    # subprocess.Popen spawns a child process and returns immediately.
    # stdout/stderr are redirected to DEVNULL to keep the terminal clean.
    # The backend process runs independently in the background.
    #
    # Note: sys.executable is the Python interpreter that's running THIS script,
    # ensuring we use the same Python environment for the backend.
    print("[1/2] Starting backend (FastAPI :8000)...")
    backend_proc = subprocess.Popen(
        [sys.executable, "main.py"],
        cwd=BACKEND_DIR,               # Run from backend/ directory
        stdout=subprocess.DEVNULL,      # Silence stdout
        stderr=subprocess.DEVNULL,      # Silence stderr
    )
    processes.append(backend_proc)
    print("       Backend started.")

    # ---- Step 2: Start frontend ----
    # On Windows, npm is npm.cmd; on Unix, it's just npm.
    # sys.platform check ensures correct command on each OS.
    print("[2/2] Starting frontend (Vite :5173)...")
    npm_cmd = "npm.cmd" if sys.platform == "win32" else "npm"
    frontend_proc = subprocess.Popen(
        [npm_cmd, "run", "dev"],
        cwd=FRONTEND_DIR,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    processes.append(frontend_proc)
    print("       Frontend started.")

    # ---- Status summary ----
    print()
    print("=" * 50)
    print("  All services running!")
    print(f"  Backend API : http://localhost:8000/docs")
    print(f"  Frontend    : http://localhost:5173")
    print("=" * 50)
    print()
    print("Press Ctrl+C to stop all services...")

    # ---- Open browser ----
    # Give services 2 seconds to initialize before opening browser.
    # This avoids the browser opening before the dev server is ready.
    time.sleep(2)
    webbrowser.open("http://localhost:5173")

    # ---- Wait for shutdown ----
    # proc.wait() blocks until the process exits.
    # When user presses Ctrl+C, KeyboardInterrupt triggers cleanup().
    try:
        for proc in processes:
            proc.wait()
    except KeyboardInterrupt:
        print("\nStopping services...")
        cleanup()


def cleanup():
    """
    Gracefully terminate all child processes.

    Called when:
      - User presses Ctrl+C (KeyboardInterrupt)
      - Process receives SIGTERM (e.g., system shutdown)
    """
    for proc in processes:
        try:
            proc.terminate()  # Sends SIGTERM on Unix, TerminateProcess on Windows
        except Exception:
            pass  # Process may already be dead
    print("All services stopped.")


if __name__ == "__main__":
    # Register signal handlers for graceful shutdown
    # Note: On Windows, SIGINT handling in subprocess contexts is limited.
    # The KeyboardInterrupt catch in main() is the primary cleanup path.
    signal.signal(signal.SIGINT, lambda s, f: cleanup())
    signal.signal(signal.SIGTERM, lambda s, f: cleanup())
    main()
