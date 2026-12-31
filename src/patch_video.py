#!/usr/bin/env python3
"""patch_video.py SKEUSE_DIR OUT_DIR: hardware H.264 recording, changed for the iPhone 6 (vtd.c = arm64 helper, enc.c = 32-bit plug-in)"""
import sys
src, w = sys.argv[1:]
def edit(name, out, reps):
    s = open(f"{src}/{name}").read()
    for a, b in reps: assert s.count(a) == 1, (a, s.count(a)); s = s.replace(a, b)
    open(f"{w}/{out}", "w").write(s)
edit("gpu_games_camera_vtd.c", "vtd.c", [
    # a crash leaves its place in the log (iOS 6's ReportCrash cannot describe 64-bit programs)
    ("int main(int argc, char **argv) {\n    signal(SIGPIPE, SIG_IGN);\n", """static void crashed(int sig) {
    void *pc[40]; fprintf(stderr, "crash: signal %d\\n", sig); backtrace_symbols_fd(pc, backtrace(pc, 40), 2); signal(sig, SIG_DFL); raise(sig);
}
int main(int argc, char **argv) {
    signal(SIGPIPE, SIG_IGN); signal(SIGSEGV, crashed); signal(SIGBUS, crashed); signal(SIGABRT, crashed);
"""),
    ("#include <sys/un.h>\n", "#include <sys/un.h>\n#include <execinfo.h>\n#include <fcntl.h>\n#define TRYING \"/private/var/mobile/Library/Caches/skeuse_vtd.trying\"\n"),
    ("    SYM(hCF, kCFAllocatorDefault); SYM(hCF, kCFAllocatorNull);\n", """    /* iOS 10 sends encoding to its own mediaserverd, which is not here, unless the process says it is that server */
    void (*server)(void) = (void (*)(void))dlsym(hCM, "FigServer_Initialize");
    if (!server) { LOG("missing symbol FigServer_Initialize"); return -1; }
    server();
    SYM(hCF, kCFAllocatorDefault); SYM(hCF, kCFAllocatorNull);\n"""),
    # A crash or panic inside the encoder leaves TRYING behind: from then on refuse, so recording keeps working uncompressed. Delete the file to try again.
    ("    VtdSession *s = alloc_session(1);\n    if (!s) return -12902;\n", """    if (access(TRYING, F_OK) == 0) { LOG("the hardware encoder crashed before: not used (%s)", TRYING); return -12903; }
    VtdSession *s = alloc_session(1);
    if (!s) return -12902;
    int tf = open(TRYING, O_WRONLY | O_CREAT, 0644); if (tf >= 0) { fcntl(tf, F_FULLFSYNC); close(tf); }\n"""),
    ("        NULL, NULL, NULL, (void *)enc_output_cb, s, &s->vt_sess);\n", "        NULL, NULL, NULL, (void *)enc_output_cb, s, &s->vt_sess);\n    LOG(\"encoder %ux%u %u kbps: err=%d\", w, h, bitrate_kbps, (int)err);\n"),
    ("        if (s->is_enc) A.VTCompressionSessionInvalidate(s->vt_sess);\n", "        if (s->is_enc) { A.VTCompressionSessionInvalidate(s->vt_sess); LOG(\"encoder closed\"); }\n"),
    ("    pthread_mutex_unlock(&s->lock);\n    pthread_mutex_lock(&g_sess_tbl_lock);\n    s->in_use = 0;\n", "    if (s->is_enc) unlink(TRYING);\n    pthread_mutex_unlock(&s->lock);\n    pthread_mutex_lock(&g_sess_tbl_lock);\n    s->in_use = 0;\n"),
    ("        if (!surf) { rc = send_rsp(fd, -12902, h.session_id, 0, 0, NULL, 0, NULL, 0); break; }\n        void *pb = NULL;\n", "        if (!surf) { LOG(\"surface %u not visible here\", h.arg0); rc = send_rsp(fd, -12902, h.session_id, 0, 0, NULL, 0, NULL, 0); break; }\n        surf = aligned_copy(s, surf);\n        void *pb = NULL;\n"),
    # The encoder refuses planes that do not start on a 64-byte boundary, and iOS 6's do not: give it an aligned copy (kept in fmt_desc, which encoder sessions leave empty and destroy_session frees).
    ("static OSStatus create_enc_session(", """static void *create_nv12_global_surface(uint32_t w, uint32_t h);
static void *aligned_copy(VtdSession *s, void *src) {        /* returns a reference the caller releases, like IOSurfaceLookup */
    if (!(((uintptr_t)A.IOSurfaceGetBaseAddressOfPlane(src, 0) | (uintptr_t)A.IOSurfaceGetBaseAddressOfPlane(src, 1) | A.IOSurfaceGetBytesPerRowOfPlane(src, 0) | A.IOSurfaceGetBytesPerRowOfPlane(src, 1)) & 63)) return src;
    if (!s->fmt_desc) { s->fmt_desc = create_nv12_global_surface(s->width, s->height); void *d = s->fmt_desc;
        LOG("frames are not aligned: %p %p rows %zu %zu, copying to %p %p rows %zu %zu", A.IOSurfaceGetBaseAddressOfPlane(src, 0), A.IOSurfaceGetBaseAddressOfPlane(src, 1), A.IOSurfaceGetBytesPerRowOfPlane(src, 0), A.IOSurfaceGetBytesPerRowOfPlane(src, 1),
            d ? A.IOSurfaceGetBaseAddressOfPlane(d, 0) : 0, d ? A.IOSurfaceGetBaseAddressOfPlane(d, 1) : 0, d ? A.IOSurfaceGetBytesPerRowOfPlane(d, 0) : 0, d ? A.IOSurfaceGetBytesPerRowOfPlane(d, 1) : 0); }
    void *dst = s->fmt_desc;
    if (!dst || A.IOSurfaceLock(src, 1, NULL)) return src;
    if (A.IOSurfaceLock(dst, 0, NULL)) { A.IOSurfaceUnlock(src, 1, NULL); return src; }
    for (size_t p = 0; p < 2; p++) {
        const uint8_t *f = A.IOSurfaceGetBaseAddressOfPlane(src, p); uint8_t *t = A.IOSurfaceGetBaseAddressOfPlane(dst, p);
        size_t fr = A.IOSurfaceGetBytesPerRowOfPlane(src, p), tr = A.IOSurfaceGetBytesPerRowOfPlane(dst, p), n = s->width < fr ? s->width : fr, rows = A.IOSurfaceGetHeightOfPlane(src, p);
        if (rows > s->height >> p) rows = s->height >> p;
        for (size_t y = 0; f && t && y < rows; y++) memcpy(t + y * tr, f + y * fr, n);
    }
    A.IOSurfaceUnlock(dst, 0, NULL); A.IOSurfaceUnlock(src, 1, NULL);
    A.CFRetain(dst); A.CFRelease(src); return dst;
}

static OSStatus create_enc_session("""),
    ("    size_t (*IOSurfaceGetBytesPerRowOfPlane)(void *, size_t);\n", "    size_t (*IOSurfaceGetBytesPerRowOfPlane)(void *, size_t);\n    size_t (*IOSurfaceGetHeightOfPlane)(void *, size_t);\n"),
    ("SYM(hIO, IOSurfaceGetBytesPerRowOfPlane);\n", "SYM(hIO, IOSurfaceGetBytesPerRowOfPlane); SYM(hIO, IOSurfaceGetHeightOfPlane);\n"),
    ("    uint32_t y_sz  = y_bpr * h;\n", "    uint32_t y_sz  = y_bpr * ((h + 15u) & ~15u);              /* the encoder works in 16x16 blocks */\n"),
    ("    uint32_t uv_sz  = uv_bpr * uv_h;\n", "    uint32_t uv_sz  = uv_bpr * ((uv_h + 7u) & ~7u);\n"),
    ("            rc = send_rsp(fd, 0, s->id, s->enc_keyframe, s->enc_avcc_len,\n", "            unlink(TRYING);\n            rc = send_rsp(fd, 0, s->id, s->enc_keyframe, s->enc_avcc_len,\n"),
    ("            rc = send_rsp(fd, err ? err : s->enc_status, s->id, 0, 0, NULL, 0, NULL, 0);\n", "            LOG(\"frame failed: err=%d status=%d got=%d bytes=%u\", (int)err, (int)s->enc_status, s->enc_got_frame, s->enc_nal_len);\n            rc = send_rsp(fd, err ? err : s->enc_status, s->id, 0, 0, NULL, 0, NULL, 0);\n"),
])
edit("gpu_games_camera_h264h2_enc.c", "enc.c", [
    # AVAssetWriter throws when an app sets a property that is not listed here (Vine: AverageBitRate). An empty description means any value is fine.
    # shortcut: accepted but not used (the bit rate follows the picture size), pass AverageBitRate to the helper when an app needs smaller files.
    ("    if (outDict) *outDict = p_CFDictionaryCreateMutable(*p_kCFAllocatorDefault, 0, p_kCFTypeDictionaryKeyCallBacks, p_kCFTypeDictionaryValueCallBacks);\n    return 0;\n", """    static const char *const names[] = { "AverageBitRate", "MaxKeyFrameInterval", "MaxKeyFrameIntervalDuration", "ProfileLevel", "AllowFrameReordering", "ExpectedFrameRate",
        "DataRateLimits", "H264EntropyMode", "RealTime", "Depth", "CleanAperture", "PixelAspectRatio", "ColorPrimaries", "TransferFunction", "YCbCrMatrix" };
    if (!outDict) return 0;
    CFMutableDictionaryRef d = p_CFDictionaryCreateMutable(*p_kCFAllocatorDefault, 0, p_kCFTypeDictionaryKeyCallBacks, p_kCFTypeDictionaryValueCallBacks);
    CFDictionaryRef any = p_CFDictionaryCreateMutable(*p_kCFAllocatorDefault, 0, p_kCFTypeDictionaryKeyCallBacks, p_kCFTypeDictionaryValueCallBacks);
    for (unsigned i = 0; d && any && i < sizeof names / sizeof *names; i++) {
        CFStringRef k = p_CFStringCreateWithCString(*p_kCFAllocatorDefault, names[i], 0x08000100);
        if (k) { p_CFDictionarySetValue(d, k, any); p_CFRelease(k); }
    }
    if (any) p_CFRelease(any);
    *outDict = d;
    return 0;
"""),
    ("(uint32_t)enc->height), 4000u, 0\n", "(uint32_t)enc->height), (uint32_t)(enc->width * enc->height / 125), 0   /* kbps: 16.6 Mbit/s at 1080p, like the iPhone 5 */\n"),
    ("/var/log/skeuse_h264enc.log", "/private/var/tmp/skeuse_h264enc.log"),
    ("    if (connect(fd, (struct sockaddr *)&sa, sizeof(sa)) != 0) {\n", "    if (connect(fd, (struct sockaddr *)&sa, sizeof(sa)) != 0) {\n        h264log(\"[h264hw] no helper: errno %d\\n\", errno);\n"),
])
