#!/usr/bin/env python3
"""patch_camera.py IN OUT n61_sensors.h: the 6S camera plug-in, changed for the iPhone 6"""
import re, sys
s = open(sys.argv[1]).read(); mine = open(sys.argv[3]).read()
def one(a, b):
    global s; assert s.count(a) == 1, (a, s.count(a)); s = s.replace(a, b)
one("%s/adc-poseidon.bin", "%s/adc-athena.bin")
one("bool still = sw == 4032 && sh == 3024 && w == 3264 && h == 2448;", "bool still = false;   /* the iPhone 6 sensor is 3264x2448 already */")
s = re.sub(r"\b4032\b", "3264", s); s = re.sub(r"\b3024\b", "2448", s)
one("return !h6_is_6s();", "(void)h6_is_6s; return 0;   /* mounted like the 6s: iOS 10 previews both at 90 degrees */")
a, b = s.index("static const char *pick_setfile("), s.index("/* Caller must hold dev->isp_lock */\nstatic int isp_ensure_setfile_locked("); s = s[:a] + s[b:]
a, b = s.index("static void choose_isp_preset("), s.index("/* -------------------------------------------------------------------------- */\n/* Frame Delivery"); s = s[:a] + s[b:]
one("/* Caller must hold dev->isp_lock */\nstatic int isp_ensure_setfile_locked(", mine + "\n/* Caller must hold dev->isp_lock */\nstatic int isp_ensure_setfile_locked(")
one("    CFMutableDictionaryRef io_props = dict_create();\n", """    CFMutableDictionaryRef io_props = dict_create();
    CFStringRef glob = p_CFStringCreateWithCString(NULL, "IOSurfaceIsGlobal", kCFStringEncodingUTF8);      /* the 64-bit video encoder (patch_video.py) looks the frames up by id */
    if (glob) { p_CFDictionarySetValue(io_props, glob, *p_kCFBooleanTrue); p_CFRelease(glob); }\n""")
# Panorama takes 2592x1936 pictures, as on the iPhone 5. iOS 6 looks for 420v (ColorRange then asks for full), and the stitcher needs the frames as they are: not shrunk, not BGRA
one("H6FormatDesc         formats[5];", "H6FormatDesc         formats[6];"); one("kBackFormats[5] = {", "kBackFormats[6] = {"); one("st->num_formats = 5;", "st->num_formats = channel ? 5 : 6;")
one("        { 3264, 2448, PIXFMT_420F, 15, 20 },", "        { 2592, 1936, PIXFMT_420V, 15, 20 },\n        { 3264, 2448, PIXFMT_420F, 15, 20 },"); one("p_CFArrayCreateMutable(NULL, 5, p_kCFTypeArrayCallBacks)", "p_CFArrayCreateMutable(NULL, 0, p_kCFTypeArrayCallBacks)")
one("if (st->channel == 0 && out_w > 1920) {", "if (st->channel == 0 && out_w > 1920 && out_w != 2592) {")
one("for (int i = 0; i < H6_NUM_SLOTS; i++) {\n        /* Allocate an independent BGRA preview buffer */", "for (int i = 0; i < H6_NUM_SLOTS && out_w != 2592; i++) {\n        /* Allocate an independent BGRA preview buffer */")
# the gyroscope step of Panorama fails without an answer; 0 = Apple's default (iOS 6 sets another value on the iPhone 4 only)
one("    h6log(\"[h6isp] Stream[%u] CopyProperty(%s) -> NOT FOUND (-12784)\\n\", st->channel, kname);", "    if (!strcmp(kname, \"AdditionalPTSOffset\")) { int32_t zero = 0; *(CFTypeRef *)valueOut = p_CFNumberCreate(NULL, kCFNumberSInt32Type, &zero); return 0; }\n    h6log(\"[h6isp] Stream[%u] CopyProperty(%s) -> NOT FOUND (-12784)\\n\", st->channel, kname);")
one("for (int i = 0; i < 5; i++) {\n        CMVideoFormatDescriptionRef", "for (int i = 0; i < st->num_formats; i++) {\n        CMVideoFormatDescriptionRef")
a = s.index("typedef struct {\n    uint32_t cfg_idx;"); b = s.index("} H6ISPPreset;") + len("} H6ISPPreset;"); d = s[a:b]; s = s[:a] + s[b:]; one("/* N61_PRESET_TYPE */", d)
one("const char *sf_name = pick_setfile(st->channel, mod_id, sf_var, &exact_len);", "char sf_name[16]; pick_setfile(st->channel, &sensor_id, mod_id, sf_name); st->hw_sensor_id = sensor_id;")
one("choose_isp_preset(st->channel, out_w, out_h, &preset);", "choose_isp_preset(st->hw_sensor_id, out_w, out_h, &preset);")
one("        if (st->ae_enabled) {\n            struct __attribute__((packed)) { uint32_t r; uint16_t op, pad; uint32_t ch; }\n                c200", """        /* the front sensor's mode runs at 60 fps, iOS 6 expects at most 30 (8.8 fixed point) */
        uint32_t fps[4] = {0, 0x0208, st->channel, (out_w == 2592 ? st->max_fps : 30) << 8}; isp_send_cmd(dev->conn, fps, sizeof(fps), "SetMaximumFrameRate");
        /* Panorama: iOS 6 asks for a steady 20. Left alone, the sensor gives 30 in good light (too fast for the stitcher: it runs out of buffers) and 15 in the dark */
        if (out_w == 2592) { fps[0] = 0; fps[1] = 0x020a; fps[3] = st->min_fps << 8; isp_send_cmd(dev->conn, fps, sizeof(fps), "SetMinimumFrameRate"); }
        if (st->ae_enabled) {\n            struct __attribute__((packed)) { uint32_t r; uint16_t op, pad; uint32_t ch; }\n                c200""")
# After Start the stitcher drops frames until they say that focus, exposure, white balance and tone are locked, or 30 have passed (1 to 2 seconds). The lens rests unless a focus
# sweep runs; tone is locked with the exposure, by the command iOS 10's LockDynamicToneCurveNow sends (iOS 6 never asks this camera for it).
one("    int                  ae_locked;\n", "    int                  ae_locked;\n    int                  awb_locked;\n"); one("\n    st->ae_locked = 0;\n", "\n    st->ae_locked = st->awb_locked = 0;\n")
one("        stream_send_3a_cmd(st, 0x0201, \"LockAE\");\n", "        stream_send_3a_cmd(st, 0x0201, \"LockAE\");\n        if (st->out_w == 2592) stream_send_3a_cmd(st, 0xc304, \"ToneCurveAdaptationSuspend\");\n")
one("        stream_send_3a_cmd(st, 0x0200, \"UnlockAE\");\n", "        stream_send_3a_cmd(st, 0x0200, \"UnlockAE\");\n        if (st->out_w == 2592) stream_send_3a_cmd(st, 0xc305, \"ToneCurveAdaptationResume\");\n")
one("        stream_send_3a_cmd(st, 0x0301, \"LockAWB\");\n", "        st->awb_locked = 1;\n        stream_send_3a_cmd(st, 0x0301, \"LockAWB\");\n")
one("        stream_send_3a_cmd(st, 0x0300, \"UnlockAWB\");\n", "        st->awb_locked = 0;\n        stream_send_3a_cmd(st, 0x0300, \"UnlockAWB\");\n")
one("    if (p_kFigCaptureStreamMetadata_ExposureTime)\n        dict_set_f64(", """    if (st->out_w == 2592) {
        const char *k[5] = {"AFLocked", "AELocked", "AWBLocked", "DRCLocked", "DynamicToneCurveLocked"}; int v[5] = {!st->focus_frames, st->ae_locked, st->awb_locked, st->ae_locked, st->ae_locked};
        for (int i = 0; i < 5; i++) { CFStringRef n = p_CFStringCreateWithCString(NULL, k[i], kCFStringEncodingUTF8); if (n) { p_CFDictionarySetValue(m, n, v[i] ? *p_kCFBooleanTrue : *p_kCFBooleanFalse); p_CFRelease(n); } }
    }
    if (p_kFigCaptureStreamMetadata_ExposureTime)\n        dict_set_f64(""")
# The image processor sometimes crashes inside StartCamera. The driver then says "busy" until it has shut the crashed one down, and only a full restart brings the camera back.
one("    kr = p_IOConnectCallScalarMethod(dev->conn, 10, NULL, 0, NULL, NULL);\n    h6log(\"[h6isp] sel 10 (ISP_PowerOnCamera #1)", """    kr = p_IOConnectCallScalarMethod(dev->conn, 10, NULL, 0, NULL, NULL);
    int waited = 0; while ((uint32_t)kr == 0xe00002d5u && waited++ < 200) { usleep(100000); kr = p_IOConnectCallScalarMethod(dev->conn, 10, NULL, 0, NULL, NULL); }
    if (waited) h6log("[h6isp] === waited %d ms for the driver ===\\n", waited * 100);
    h6log("[h6isp] sel 10 (ISP_PowerOnCamera #1)""")
one("static OSStatus h6_stream_start(FigCaptureStreamRef streamRef) {", "static OSStatus h6_stream_start_once(FigCaptureStreamRef streamRef) {")
one("static OSStatus h6_stream_stop(FigCaptureStreamRef streamRef) {", """static void h6_device_shutdown_isp(H6Device *dev);
static OSStatus h6_stream_start(FigCaptureStreamRef streamRef) {
    OSStatus err = h6_stream_start_once(streamRef);
    H6Stream *st = (H6Stream *)p_CMBaseObjectGetDerivedStorage(streamRef);
    for (int n = 0; err && st && st->dev && !st->dev->active_stream_count && n < 2; n++) {
        h6log("[h6isp] === StreamStart failed (%d), restarting the image processor ===\\n", (int)err);
        h6_device_shutdown_isp(st->dev);
        for (int c = 0; c < H6_NUM_STREAMS; c++) if (st->dev->streams[c]) ((H6Stream *)p_CMBaseObjectGetDerivedStorage(st->dev->streams[c]))->setfile_loaded = 0;
        err = h6_stream_start_once(streamRef);
    }
    return err;
}

static OSStatus h6_stream_stop(FigCaptureStreamRef streamRef) {""")
one("        if (st->slots[i].pb) { p_CFRelease(st->slots[i].pb); st->slots[i].pb = NULL; }\n        st->slots[i].surf   = NULL;", """        if (st->slots[i].pb) { p_CFRelease(st->slots[i].pb); st->slots[i].pb = NULL; }
        if (st->slots[i].bgra_pb) { p_CFRelease(st->slots[i].bgra_pb); st->slots[i].bgra_pb = NULL; st->slots[i].bgra_surf = NULL; }
        st->slots[i].surf   = NULL;""")
# The driver keeps every old frame mapped for the image processor until it is told to let go; Apple's plug-in does that after each stop (selector 36).
one("""    pthread_mutex_lock(&st->lock);
    if (st->preview_queue) p_CMBufferQueueReset(st->preview_queue);
    if (st->still_queue)   p_CMBufferQueueReset(st->still_queue);
""", """    /* without st->lock: this calls back into Celestial. Nothing adds frames any more, running is 0. */
    if (st->preview_queue) p_CMBufferQueueReset(st->preview_queue);
    if (st->still_queue)   p_CMBufferQueueReset(st->still_queue);
    pthread_mutex_lock(&st->lock);
""")
one("    if (p_kFigCaptureStreamNotification_StreamStopped) {", """    pthread_mutex_lock(&dev->isp_lock);
    if (dev->isp_opened && dev->conn) h6log("[h6isp] sel 36 (FlushInactiveDARTMappings): kr=0x%08x\\n", (uint32_t)p_IOConnectCallScalarMethod(dev->conn, 36, NULL, 0, NULL, NULL));
    pthread_mutex_unlock(&dev->isp_lock);
    if (p_kFigCaptureStreamNotification_StreamStopped) {""")
# diagnosis (v23): the camera sometimes never starts again after a stop, and nothing says what mediaserverd is waiting for
one("static void h6_device_shutdown_isp(H6Device *dev);\nstatic OSStatus h6_stream_start(FigCaptureStreamRef streamRef) {\n", """static void h6_device_shutdown_isp(H6Device *dev);
static volatile int g_starts;
static void *stop_watch(void *n) {
    usleep(10000000);
    void (*dump)(const char *) = (void (*)(const char *))dlsym((void *)-2 /* RTLD_DEFAULT */, "skeuse_dump_threads");
    if (dump && g_starts == (int)(intptr_t)n) dump("10 s after a camera stop without a new start");
    return NULL;
}
static OSStatus h6_stream_start(FigCaptureStreamRef streamRef) {
    g_starts++;
""")
one('h6log("[h6isp] === StreamStop ch=%u (frames=%u stills=%u) ===\\n",', 'static int watches; pthread_t w; if (st->running && watches < 40 && !pthread_create(&w, NULL, stop_watch, (void *)(intptr_t)g_starts)) watches++;      /* shortcut: 40 a boot and never joined, remove with the diagnosis */\n    h6log("[h6isp] === StreamStop ch=%u (frames=%u stills=%u) ===\\n",')
one("extern int      usleep(unsigned int usec);", "extern int      usleep(unsigned int usec);\nextern long time(long *);")
# the log says when
one("        (void)write(g_log_fd, buf, (size_t)n);", """        char t[24]; int l = snprintf(t, sizeof t, "%ld ", time(NULL));
        (void)write(g_log_fd, t, (size_t)l); (void)write(g_log_fd, buf, (size_t)n);""")
# Flash and torch: the LED through the image processor (0x0603 on with level 1-6, 0x0602 off), the commands of Apple's own plug-in. Idea from the 6S's iOS 7 plug-in.
one("    volatile int         still_pending;\n", "    volatile int         still_pending;\n    int                  flash_mode, flash_lit, dark;      /* mode: 0 off, 1 on (automatic: Celestial decides, from NormalizedSNR); lit: 2 light on, waiting, 1 picture due */\n    float                torch_level;\n")
one("static void on_frame_done(void *refcon, kern_return_t result, void **args, uint32_t numArgs) {\n    (void)args;", """/* Caller must hold dev->isp_lock */
static void led_locked(H6Stream *st, float level) {
    if (st->channel != 0 || !st->dev->isp_powered || !st->dev->conn) return;
    uint32_t c[4] = {0, level > 0 ? 0x0603 : 0x0602, 0, level >= 1 ? 6 : level * 6 < 1 ? 1 : (uint32_t)(level * 6)};
    int err = isp_send_cmd(st->dev->conn, c, level > 0 ? 16 : 12, level > 0 ? "LEDOn" : "LEDOff");
    h6log("[h6isp] LED level %u err=%d\\n", level > 0 ? c[3] : 0, err);
}

/* Caller must hold dev->isp_lock. A flashlight tweak wants the light without the camera: power the image processor and the sensor for it (as the 6S's iOS 7 plug-in does).
 * The device's Finalize, a few seconds after the light goes off, powers the image processor down. */
static void torch_locked(H6Stream *st) {
    uint64_t sensor[3] = { st->channel, st->torch_level > 0, 0 };
    if (st->channel != 0) return;
    if (!st->running && st->torch_level > 0) {
        if (isp_ensure_powered_locked(st->dev) || isp_ensure_setfile_locked(st)) return;
        p_IOConnectCallScalarMethod(st->dev->conn, 21, sensor, 3, NULL, NULL);
    }
    led_locked(st, st->torch_level);
    if (!st->running && !(st->torch_level > 0) && st->dev->isp_powered) p_IOConnectCallScalarMethod(st->dev->conn, 21, sensor, 3, NULL, NULL);
}

static void on_frame_done(void *refcon, kern_return_t result, void **args, uint32_t numArgs) {
    (void)args;""")
one("    if (result == 0 && slot->pb && st->active_fmt_desc) {\n        H6BufferSlot *preview = slot;\n", """    if (result == 0 && st->channel == 0 && !st->flash_lit && st->frame_count % 10 == 5 && slot->surf && !p_IOSurfaceLock(slot->surf, 1, NULL)) {
        /* shortcut: dark = a dark picture although exposure is at its limit, use GetAEParams (0x0212, logged here) once its values are known */
        const uint8_t *y = p_IOSurfaceGetBaseAddressOfPlane(slot->surf, 0); size_t bpr = p_IOSurfaceGetBytesPerRowOfPlane(slot->surf, 0); uint32_t sum = 0, n = 0;
        for (uint32_t r = 0; y && r < st->out_h; r += 32) for (uint32_t c = 0; c < st->out_w; c += 32) { sum += y[r * bpr + c]; n++; }
        p_IOSurfaceUnlock(slot->surf, 1, NULL);
        st->dark = n && sum / n < 40;
        if (st->frame_count % 100 == 5) {
            uint32_t ae[9] = {0, 0x0212, 0};
            pthread_mutex_lock(&dev->isp_lock); isp_send_cmd(dev->conn, ae, sizeof ae, "GetAEParams"); pthread_mutex_unlock(&dev->isp_lock);
            h6log("[h6isp] brightness %u dark=%d exposure %u %u %u %u %u %u\\n", n ? sum / n : 0, st->dark, ae[3], ae[4], ae[5], ae[6], ae[7], ae[8]);
        }
    }
    if (result == 0 && slot->pb && st->active_fmt_desc) {
        H6BufferSlot *preview = slot;
""")
one("    recycle_free_slots_locked(st);\n    CFMutableDictionaryRef info = completed", """    if (st->flash_lit == 1 && !st->still_pending && result == 0) {
        st->flash_lit = 0;
        pthread_mutex_lock(&dev->isp_lock); led_locked(st, st->torch_level); pthread_mutex_unlock(&dev->isp_lock);
    }
    recycle_free_slots_locked(st);
    CFMutableDictionaryRef info = completed""")
one("            isp_send_cmd(dev->conn, &c840f, sizeof(c840f), \"DisableCAF\");\n        }\n", "            isp_send_cmd(dev->conn, &c840f, sizeof(c840f), \"DisableCAF\");\n        }\n        if (st->torch_level > 0) led_locked(st, st->torch_level);\n")
one("""    if (dev->isp_opened && dev->conn) {
        struct __attribute__((packed)) { uint32_t r; uint16_t op, pad; uint32_t ch; }
            c101""", """    if (dev->isp_opened && dev->conn) {
        if (st->torch_level > 0 || st->flash_lit) led_locked(st, 0);
        st->torch_level = 0; st->flash_lit = 0;
        struct __attribute__((packed)) { uint32_t r; uint16_t op, pad; uint32_t ch; }
            c101""")
one("""    if (key_eq(key, p_kFigCaptureStreamProperty_StillImageCaptureNow)) {
        pthread_mutex_lock(&st->lock);
        st->still_pending = 1;
""", """    if (!strcmp(kname, "FlashMode") || !strcmp(kname, "TorchLevel")) {
        if (kname[0] == 'F') {
            char m[32] = ""; if (value && p_CFGetTypeID(value) == p_CFStringGetTypeID()) cfstr_to_cstr((CFStringRef)value, m, sizeof m);
            st->flash_mode = !strcmp(m, "ForceFlashOn");
        } else {
            float f = 0; if (value && p_CFGetTypeID(value) == p_CFNumberGetTypeID()) p_CFNumberGetValue((CFNumberRef)value, 12 /* Float32 */, &f);
            pthread_mutex_lock(&st->dev->isp_lock);
            st->torch_level = f > 0 ? f : 0;
            torch_locked(st);
            pthread_mutex_unlock(&st->dev->isp_lock);
        }
        h6log("[h6isp] Stream[%u] SetProperty(%s): flash=%d torch=%d%%\\n", st->channel, kname, st->flash_mode, (int)(st->torch_level * 100));
        return 0;
    }

    if (key_eq(key, p_kFigCaptureStreamProperty_StillImageCaptureNow)) {
        uint32_t ae[9] = {0, 0x0212, st->channel};
        int lit = st->channel == 0 && st->running && st->flash_mode;
        pthread_mutex_lock(&st->dev->isp_lock);
        if (st->running) isp_send_cmd(st->dev->conn, ae, sizeof ae, "GetAEParams");
        if (lit && st->running) { st->flash_lit = 2; led_locked(st, 1); }
        pthread_mutex_unlock(&st->dev->isp_lock);
        h6log("[h6isp] still: flash=%d dark=%d lit=%d exposure %u %u %u %u %u %u\\n", st->flash_mode, st->dark, lit, ae[3], ae[4], ae[5], ae[6], ae[7], ae[8]);
        if (lit) usleep(500000);                            /* exposure and white balance follow the light */
        pthread_mutex_lock(&st->lock);
        st->still_pending = 1;
        if (st->flash_lit) st->flash_lit = 1;               /* 0: the camera was stopped meanwhile, which put the light out */
""")
# Celestial's automatic flash and torch come on when this stays at 15 or less; without it they always would
one("        if (kAE) { dict_set_i32(m, kAE, 0); p_CFRelease(kAE); }\n", """        if (kAE) { dict_set_i32(m, kAE, 0); p_CFRelease(kAE); }
        CFStringRef kSNR = p_CFStringCreateWithCString(NULL, "NormalizedSNR", kCFStringEncodingUTF8);
        if (kSNR) { dict_set_f64(m, kSNR, st->dark ? 5 : 30); p_CFRelease(kSNR); }
""")
one("        add_supported_prop(d, p_kFigCaptureStreamProperty_AEEnabled,", """        if (st->channel == 0) {
            CFStringRef fm = p_CFStringCreateWithCString(NULL, "FlashMode", kCFStringEncodingUTF8), tl = p_CFStringCreateWithCString(NULL, "TorchLevel", kCFStringEncodingUTF8);
            add_supported_prop(d, &fm, p_kFigCapturePropertyReadWriteStatus_ReadWrite, p_kFigCapturePropertyType_String); if (fm) p_CFRelease(fm);
            add_supported_prop(d, &tl, p_kFigCapturePropertyReadWriteStatus_ReadWrite, p_kFigCapturePropertyType_Number); if (tl) p_CFRelease(tl);
        }
        add_supported_prop(d, p_kFigCaptureStreamProperty_AEEnabled,""")
# After a stop the driver hands back the old session's buffers only once the next session runs. Counted as frames, those put new, still empty buffers on the screen: a green flash
# at every photo/video switch. Each buffer's refcon carries the session's number in its two spare low bits; "done" from another session is ignored.
one("    volatile int         still_pending;\n", "    volatile int         still_pending;\n    unsigned             session;\n")
one("arg.refcon    = (uint64_t)(uintptr_t)s;", "arg.refcon    = (uint64_t)((uintptr_t)s | (st->session & 3));")
one("bufs[i].refcon    = (uint64_t)(uintptr_t)&st->slots[i];", "bufs[i].refcon    = (uint64_t)((uintptr_t)&st->slots[i] | (st->session & 3));")
one("        struct H6ISPSendBufferArgs bufs[H6_NUM_SLOTS];\n", "        struct H6ISPSendBufferArgs bufs[H6_NUM_SLOTS];\n        st->session++;\n")
one("    H6BufferSlot *slot = (H6BufferSlot *)refcon;\n", "    _Static_assert(_Alignof(H6BufferSlot) >= 4, \"two spare bits\");\n    H6BufferSlot *slot = (H6BufferSlot *)((uintptr_t)refcon & ~(uintptr_t)3);\n")
one("    pthread_mutex_lock(&st->lock);\n    slot->in_isp = 0;\n", """    pthread_mutex_lock(&st->lock);
    if (((uintptr_t)refcon & 3) != (st->session & 3)) {
        h6log("[h6isp] ch=%u buffer %u from an earlier session, ignored\\n", st->channel, slot->index);
        pthread_mutex_unlock(&st->lock);
        return;
    }
    slot->in_isp = 0;
""")
# /private/var/tmp is emptied at every boot; standard error is skeuse_msd.log, which stays
one("g_log_fd = open(H6_LOG_PATH, O_WRONLY | O_CREAT | O_APPEND, 0644);", "g_log_fd = 2;")
open(sys.argv[2], "w").write(s)
