"""Time bounded, finite local process tests including stdin and startup."""
import subprocess
import threading
import time


def measure(argv, data, *, seconds, cwd=None, env=None):
    """Return (completed process, elapsed seconds) or raise TimeoutError.

    data must be bytes. Only the direct child is stopped. Use finite, trusted
    programs with bounded output and no long-lived descendants.
    """
    if not isinstance(argv,(tuple,list)) or not argv or not isinstance(data,bytes):
        raise ValueError("Use an argument list and bytes input")
    if not 0 < seconds < float("inf"):
        raise ValueError("Budget must be positive and finite")
    start = time.monotonic()
    expired = threading.Event()
    with subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, cwd=cwd, env=env) as proc:
        def expire():
            if proc.poll() is None:
                expired.set()
                proc.kill()

        timer = threading.Timer(max(0, seconds - (time.monotonic() - start)), expire)
        timer.daemon = True
        timer.start()
        try:
            stdout, stderr = proc.communicate(input=data)
        finally:
            timer.cancel()
            timer.join()
        elapsed = time.monotonic() - start
        if expired.is_set() or elapsed > seconds:
            raise TimeoutError(f"Exceeded {seconds:g} seconds including process startup and I/O")
        return subprocess.CompletedProcess(argv, proc.returncode, stdout, stderr), elapsed
