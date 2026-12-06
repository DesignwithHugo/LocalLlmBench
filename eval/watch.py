"""inotify logger: python3 watch.py <log> <dir>...  Logs '<time> <path>' for every file open under the dirs."""
import ctypes, os, struct, sys, time
libc = ctypes.CDLL("libc.so.6", use_errno=True)
IN_OPEN, IN_CREATE, IN_ISDIR = 0x20, 0x100, 0x40000000
fd = libc.inotify_init()
wd = {}
def add(d):
    for root, dirs, _ in os.walk(d):
        dirs[:] = [x for x in dirs if x != ".git"]
        w = libc.inotify_add_watch(fd, root.encode(), IN_OPEN | IN_CREATE)
        if w >= 0: wd[w] = root
for d in sys.argv[2:]: add(d)
log = open(sys.argv[1], "a", buffering=1)
while True:
    buf = os.read(fd, 65536); i = 0
    while i < len(buf):
        w, mask, _, n = struct.unpack_from("iIII", buf, i)
        name = buf[i + 16:i + 16 + n].rstrip(b"\0").decode(errors="replace"); i += 16 + n
        p = os.path.join(wd.get(w, "?"), name)
        if mask & IN_CREATE and mask & IN_ISDIR: add(p)
        elif mask & IN_OPEN and not mask & IN_ISDIR: log.write(f"{time.time():.3f} {p}\n")
