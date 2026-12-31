#!/usr/bin/env python3
"""patch_compat.py FILE: graphics errors go to syslog"""
import sys
p = sys.argv[1]; s = open(p).read()
for a, b in (("""    (void)oslog;
    (void)type;
    return false;""", "    (void)oslog;\n    return type >= 0x10;      /* error, fault */"),
             ("    (void)dso; (void)log; (void)type; (void)format; (void)buf; (void)size;\n", """    (void)dso; (void)log; if (type < 0x10) return;
    const char *a = size >= 8 && (buf[2] & 0xf0) == 0x20 && buf[3] == 4 ? *(const char *const *)(buf + 4) : "";      /* the first argument, if it is a string */
    syslog(3 /* LOG_ERR */, "os_log: %s [%s]", format ? format : "", a ? a : "");
""")): assert s.count(a) == 1, a; s = s.replace(a, b)
i = s.index("/* ---- 1. os_log"); open(p, "w").write(s[:i] + "extern void syslog(int, const char *, ...);\n" + s[i:])
