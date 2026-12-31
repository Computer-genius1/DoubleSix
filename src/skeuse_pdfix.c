// skeuse_pdfix.dylib - injected into powerd on iPhone 6 (n61) via com.apple.powerd.plist.
//
// Root cause (RE'd from the pulled powerd + its crash reports):
//   powerd SIGSEGV crash-loops at startup (~120x/boot, KeepAlive respawn) in its
//   power-source/battery config path (pmconfigd). The faulting instruction is
//     ldr.w r0,[r11,#8] ; blx _CFDictionaryGetValue   (powerd+0x2c3a)
//   i.e. CFDictionaryGetValue(dict=NULL, key). On n61 that sub-dictionary is NULL;
//   CF dereferences the NULL dict -> EXC_BAD_ACCESS at 0x0.
//   The callers ALREADY null-check the *result* (powerd+0x2c6c / +0x2caa branch to a
//   defaults-builder when the lookup is NULL), so returning NULL for a NULL dict is
//   exactly the behavior they expect. Apple just never guarded the dict arg being NULL,
//   an invariant their own hardware upheld but n61's power driver does not.
//
// Fix: interpose CFDictionaryGetValue process-wide in powerd. NULL dict -> return NULL
// (handled by callers). Any non-NULL dict -> call through to the real CF (dyld does not
// apply an image's interpose to its own references, so this does not recurse).
// Reversible: remove DYLD_INSERT_LIBRARIES from com.apple.powerd.plist.

#include <stdio.h>

typedef const void* CFTypeRef;
extern CFTypeRef CFDictionaryGetValue(CFTypeRef theDict, const void* key);

static int g_hits;
static void L(const char* s){
    FILE* f = fopen("/var/mobile/Library/Logs/skeuse_pdfix.log", "a");
    if (f) { fputs(s, f); fclose(f); }
}

static CFTypeRef my_CFDictionaryGetValue(CFTypeRef d, const void* k){
    if (!d) {                                  // the n61 crash case
        if (g_hits < 8) { g_hits++; L("CFDictionaryGetValue(NULL) guarded\n"); }
        return 0;
    }
    return CFDictionaryGetValue(d, k);         // real CF (interpose skips own image)
}

__attribute__((used)) static struct { const void* r; const void* o; }
_ip __attribute__((section("__DATA,__interpose"))) =
    { (const void*)my_CFDictionaryGetValue, (const void*)CFDictionaryGetValue };

__attribute__((constructor)) static void init(void){ L("=== skeuse_pdfix loaded ===\n"); }
