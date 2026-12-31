#!/usr/bin/env python3
"""patch_tweaks.py IN OUT: the 6S tweak loader, changed for the iPhone 6"""
import sys
s = open(sys.argv[1]).read()
for a, b in (('    if (!strcmp(name, "MobileSafety")) return 1;\n', '    if (!strcmp(name, "MobileSafety")) return 1;\n    if (skeuse_tweak_bad(name)) { tlog("leaving out %s: it crashed this app", name, ""); return 1; }\n'),
             ("        void *h = dlopen(lp, RTLD_NOW | RTLD_GLOBAL);\n", "        skeuse_loading = want[i]; void *h = dlopen(lp, RTLD_NOW | RTLD_GLOBAL); skeuse_loading = NULL;\n"),
             ('open("/private/var/tmp/skeuse_tweaks.log", O_WRONLY | O_CREAT | O_APPEND, 0666)', "skeuse_log_open()"),
             # Substrate 0.9.6301's own loader (SubstrateLoader.dylib, disassembled) loads a tweak when ANY filter kind matches, with or without Mode
             ("    return any ? hits > 0 : hits == kinds;\n", "    (void)any; return hits > 0;\n"),
             ("void skeuse_ms_patch_msh(void);", "void skeuse_ms_patch_msh(void); extern const char *skeuse_loading; int skeuse_tweak_bad(const char *), skeuse_log_open(void);")):
    assert s.count(a) == 1, (a, s.count(a)); s = s.replace(a, b)
open(sys.argv[2], "w").write(s)
