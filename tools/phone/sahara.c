#include <time.h>
/*
 * Skeuse - iOS 6.1.4 on iPhone SE (1st gen, A9).
 * Copyright (C) 2026  KiwiOnGit
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU General Public License as published by
 * the Free Software Foundation, either version 2 of the License, or
 * (at your option) any later version.
 */

/* skeuse_sahara.c — Qualcomm Sahara v2 HSIC firmware loader for iPhone SE (Mav10 / MDM9625M). */
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#include <fcntl.h>
#include <unistd.h>
#include <dlfcn.h>

typedef uint32_t mach_port_t, io_service_t, io_object_t, io_iterator_t, io_connect_t;
typedef int kern_return_t;
typedef const void *CFTypeRef, *CFStringRef, *CFDictionaryRef;
typedef void *CFMutableDictionaryRef;

extern mach_port_t mach_task_self_;
extern void *IOServiceMatching(const char *name);
extern io_service_t IOServiceGetMatchingService(mach_port_t m, void *matching);
extern io_object_t IOIteratorNext(io_iterator_t it);
extern kern_return_t IORegistryEntryCreateCFProperties(io_service_t entry, CFMutableDictionaryRef *props, CFTypeRef alloc, uint32_t opts);
extern kern_return_t IOServiceOpen(io_service_t s, mach_port_t task, uint32_t type, io_connect_t *c);
extern kern_return_t IOServiceClose(io_connect_t c);
extern kern_return_t IOObjectRelease(io_object_t o);
extern kern_return_t IORegistryEntryGetRegistryEntryID(io_service_t e, uint64_t *id);
extern CFStringRef CFStringCreateWithCString(CFTypeRef a, const char *s, uint32_t enc);
extern const void *CFDictionaryGetValue(CFDictionaryRef d, const void *k);
extern void CFRelease(CFTypeRef cf);
extern io_service_t IORegistryEntryFromPath(mach_port_t m, const char *path);
extern CFTypeRef IORegistryEntryCreateCFProperty(io_service_t entry, CFStringRef key, CFTypeRef alloc, uint32_t opts);
extern const uint8_t *CFDataGetBytePtr(CFTypeRef d);

typedef kern_return_t (*fn_GetMatching)(mach_port_t, void *, io_iterator_t *);
typedef kern_return_t (*fn_CallMethod)(io_connect_t, uint32_t, const uint64_t *, uint32_t, const void *, size_t, uint64_t *, uint32_t *, void *, size_t *);
typedef kern_return_t (*fn_SetProp)(io_service_t, CFStringRef, CFTypeRef);
static int (*pCFNum)(CFTypeRef, int, void *);

#define FW_DIR   "/usr/local/standalone/firmware/Baseband/Mav10"
#define BBFS_DIR "/private/var/wireless/baseband_data/bbfs"

static int g_id, g_restore, g_bounce, g_keep, g_seed, g_show, g_ready, g_poll, g_warm;
extern uint32_t arc4random(void);

static const char *image_path(uint32_t id, int *optional_efs) {
    if (optional_efs) *optional_efs = 0;
    switch (id) {
        case 21: return g_restore ? FW_DIR "/restoresbl1.mbn" : FW_DIR "/sbl1.mbn";
        case 23: return FW_DIR "/rpm.mbn";
        case 25: return FW_DIR "/tz.mbn";
        case 6:  return FW_DIR "/apps.mbn";
        case 8:  return FW_DIR "/qdsp6sw.mbn";
        case 31: return FW_DIR "/mba.mbn";
        case 28: return FW_DIR "/dsp3.mbn";
        case 29: return FW_DIR "/acdb.mbn";
        case 30: return FW_DIR "/wdt.mbn";
        case 0x43464700u: return FW_DIR "/bbcfg.mbn";       // "CFG\0"
        case 16: if (optional_efs) *optional_efs = 1; return BBFS_DIR "/efs1.bin";
        case 17: if (optional_efs) *optional_efs = 1; return BBFS_DIR "/efs2.bin";
        case 20: if (optional_efs) *optional_efs = 1; return BBFS_DIR "/efs3.bin";
        case 0x50524f56u: if (optional_efs) *optional_efs = 1; return BBFS_DIR "/prov.der";  // "PROV"
        case 0x43414c00u: if (optional_efs) *optional_efs = 1; return BBFS_DIR "/cal.der";   // "CAL\0"
        case 0x50414300u: if (optional_efs) *optional_efs = 1; return BBFS_DIR "/bbpac.der"; // "PAC\0"
        case 0x41435400u: if (optional_efs) *optional_efs = 1; return BBFS_DIR "/act.der";   // "ACT\0"
        default: return NULL;
    }
}

static int get_int(CFDictionaryRef p, const char *name) {
    CFStringRef k = CFStringCreateWithCString(0, name, 0x08000100);
    CFTypeRef v = CFDictionaryGetValue(p, k);
    CFRelease(k);
    int out = -1;
    if (v && pCFNum) pCFNum(v, 3, &out);
    return out;
}

static kern_return_t usb_read(fn_CallMethod callM, io_connect_t c, void *buf, size_t *len) {
    uint64_t in6[5] = { 1, 4000, 4000, 0, 0 }; /* first start after an erase is slow */
    return callM(c, 6, in6, 5, 0, 0, 0, 0, buf, len);
}

static kern_return_t usb_write_all(fn_CallMethod callM, io_connect_t c, const uint8_t *buf, size_t len) {
    uint64_t in7[5] = { 2, 5000, 5000, 0, 0 };
    size_t off = 0;
    while (off < len) {
        size_t chunk = len - off;
        if (chunk > 4096) chunk = 4096;
        kern_return_t kr = callM(c, 7, in7, 5, buf + off, chunk, 0, 0, 0, 0);
        if (kr != 0) return kr;
        off += chunk;
    }
    return 0;
}

static void list_usb(fn_GetMatching pGetMatching) {
    io_iterator_t it = 0;
    pGetMatching(0, IOServiceMatching("IOUSBHostInterface"), &it);
    io_object_t o;
    int n = 0;
    while (it && (o = IOIteratorNext(it))) {
        CFMutableDictionaryRef p = 0;
        if (IORegistryEntryCreateCFProperties(o, &p, 0, 0) == 0 && p) {
            uint64_t rid = 0; IORegistryEntryGetRegistryEntryID(o, &rid);
            printf("  USB_IF[%d]: id=0x%llx vid=0x%04x pid=0x%04x if=%d cls=%d sub=%d proto=%d\n",
                   n++, rid, get_int(p, "idVendor"), get_int(p, "idProduct"),
                   get_int(p, "bInterfaceNumber"), get_int(p, "bInterfaceClass"),
                   get_int(p, "bInterfaceSubClass"), get_int(p, "bInterfaceProtocol"));
            CFRelease(p);
        }
        IOObjectRelease(o);
    }
    if (it) IOObjectRelease(it);
    if (n == 0) printf("  (no IOUSBHostInterface found)\n");
}

/* --ecid: the phone's chip ID, which Apple's signature for the modem software is made for */
static int print_ecid(void) {
    io_service_t e = IORegistryEntryFromPath(0, "IODeviceTree:/chosen"); uint64_t v = 0;
    CFTypeRef d = e ? IORegistryEntryCreateCFProperty(e, CFStringCreateWithCString(0, "unique-chip-id", 0x08000100), 0, 0) : 0;
    if (d) memcpy(&v, CFDataGetBytePtr(d), 8);
    if (v) printf("%llu\n", (unsigned long long)v);
    return !v;
}

static int read_ids(fn_CallMethod callM, io_connect_t c) {
    int fd = open("/private/var/root/bb_ids.bin", O_WRONLY | O_CREAT | O_TRUNC, 0600);
    uint32_t p[128]; size_t n = sizeof p;
    if (fd < 0 || usb_read(callM, c, p, &n) || p[0] != 11) { printf("sahara: no command mode (cmd %u)\n", p[0]); return -1; }
    for (uint32_t cmd = 1; cmd <= 3; cmd++) {
        uint32_t ex[3] = { 13, 12, cmd }, ed[3] = { 15, 12, cmd };
        n = sizeof p;
        if (usb_write_all(callM, c, (uint8_t *)ex, 12) || usb_read(callM, c, p, &n) || p[0] != 14) { printf("sahara: exec %u refused (cmd %u, %u)\n", cmd, p[0], p[2]); return -1; }
        uint32_t want = p[3]; n = sizeof p;
        if (usb_write_all(callM, c, (uint8_t *)ed, 12) || usb_read(callM, c, p, &n)) return -1;
        uint32_t h[2] = { cmd, (uint32_t)n };
        (void)write(fd, h, 8); (void)write(fd, p, n);
        printf("sahara: exec %u -> %zu bytes (%u announced)\n", cmd, n, want);
    }
    close(fd); return 0;
}

static int run_sahara_session(fn_CallMethod callM, io_connect_t c) {
    uint64_t seize = 1;
    if (callM(c, 0, &seize, 1, 0, 0, 0, 0, 0, 0) != 0) { printf("sahara: Open failed\n"); return -1; }

    int cur_fd = -1;
    uint32_t cur_id = 0xffffffffu;
    size_t io_cap = 1024 * 1024;
    uint8_t *io_buf = malloc(io_cap);
    uint32_t pkt[512];
    int rc = 0;

    for (;;) {
        size_t osz = sizeof(pkt);
        memset(pkt, 0, sizeof(pkt));
        kern_return_t kr = usb_read(callM, c, pkt, &osz);
        if (kr != 0 || osz < 8) {
            printf("sahara: read ended kr=0x%x osz=%zu\n", kr, osz);
            rc = -1;
            break;
        }
        uint32_t cmd = pkt[0];
        if (cmd == 1) { // SAHARA_HELLO
            printf("sahara: HELLO ver=%u min=%u maxcmd=%u mode=%u\n", pkt[2], pkt[3], pkt[4], pkt[5]);
            uint32_t rsp[12] = { 2, 48, pkt[2], pkt[3], 0, g_id ? 3 : pkt[5], g_seed ? arc4random() : 0,0,0,0,0,0 };
            if (usb_write_all(callM, c, (const uint8_t *)rsp, 48) != 0) { printf("sahara: HELLO_RSP write failed\n"); rc = -1; break; }
            if (g_id) { rc = read_ids(callM, c) ? -1 : 2; break; }
        } else if (cmd == 0xa0) { // MAVERICK_ERASE_QUERY
            printf("sahara: MAVERICK_ERASE_QUERY len=%u erase_ind=%u\n", pkt[1], pkt[2]);
            uint32_t rsp[4] = { 0xa1, 16, 0, 0x48534943u }; // erase=0, HSIC cookie
            if (usb_write_all(callM, c, (const uint8_t *)rsp, 16) != 0) { printf("sahara: ERASE_RSP write failed\n"); rc = -1; break; }
        } else if (cmd == 0xa2) { // MAVERICK_ROOT_MANIFEST_QUERY
            printf("sahara: MAVERICK_ROOT_MANIFEST_QUERY len=%u\n", pkt[1]);
            if (g_restore) unlink(FW_DIR "/bbticket.der"); /* restore mode: only a ticket made for this boot's nonce is accepted; restore.sh delivers it */
            { int qfd = open("/private/var/root/bb_manifest_query.bin", O_WRONLY | O_CREAT | O_TRUNC, 0600);
              if (qfd >= 0) { (void)write(qfd, pkt, osz); close(qfd); } printf("sahara: query is %zu bytes (saved)\n", osz); }
            int tfd = open(FW_DIR "/bbticket.der", O_RDONLY);
            for (int w = 0; g_restore && tfd < 0 && w < 600; w++) { usleep(100000); tfd = open(FW_DIR "/bbticket.der", O_RDONLY); }
            if (tfd < 0) { printf("sahara: failed to open bbticket.der\n"); rc = -2; break; }
            ssize_t tlen = read(tfd, io_buf + 8, io_cap - 8);
            close(tfd);
            if (tlen <= 0) { printf("sahara: empty bbticket.der\n"); rc = -2; break; }
            uint32_t *hdr = (uint32_t *)io_buf;
            hdr[0] = 0xa3;
            hdr[1] = (uint32_t)(tlen + 8);
            printf("sahara: sending MAVERICK_ROOT_MANIFEST_RSP (%zd bytes bbticket.der)\n", tlen);
            if (usb_write_all(callM, c, io_buf, (size_t)tlen + 8) != 0) { printf("sahara: MANIFEST_RSP write failed\n"); rc = -1; break; }
        } else if (cmd == 0xa5) { // MAVERICK_SEND_HASHES_QUERY
            printf("sahara: MAVERICK_SEND_HASHES_QUERY len=%u -> replying success=1\n", pkt[1]);
            uint32_t rsp[3] = { 0xa6, 12, 1 };
            if (usb_write_all(callM, c, (const uint8_t *)rsp, 12) != 0) { printf("sahara: HASH_RSP write failed\n"); rc = -1; break; }
        } else if (cmd == 0xa4) { // MAVERICK_END
            printf("sahara: MAVERICK_END! (len=%u) -> sending SAHARA_DONE\n", pkt[1]);
            uint32_t done[2] = { 5, 8 };
            if (usb_write_all(callM, c, (const uint8_t *)done, 8) != 0) { printf("sahara: DONE write failed\n"); rc = -1; break; }
        } else if (cmd == 3 || cmd == 18) { // SAHARA_READ_DATA / SAHARA_READ_DATA_64
            uint32_t img_id;
            uint64_t off, dlen;
            if (cmd == 3) {
                img_id = pkt[2]; off = pkt[3]; dlen = pkt[4];
            } else {
                uint64_t *p64 = (uint64_t *)(pkt + 2);
                img_id = (uint32_t)p64[0]; off = p64[1]; dlen = p64[2];
            }
            if (img_id != cur_id) {
                if (cur_fd >= 0) { close(cur_fd); cur_fd = -1; }
                int opt_efs = 0;
                const char *p = image_path(img_id, &opt_efs);
                printf("sahara: requesting image_id=%u (0x%08x, cmd=%u, off=%llu, len=%llu) -> %s\n",
                       img_id, img_id, cmd, (unsigned long long)off, (unsigned long long)dlen, p ? p : "UNKNOWN!");
                if (!p) { rc = -2; break; }
                cur_fd = open(p, O_RDONLY);
                if (cur_fd < 0) {
                    if (opt_efs) {
                        printf("sahara: optional EFS %s missing -> zero-filling %llu bytes\n", p, (unsigned long long)dlen);
                    } else {
                        printf("sahara: failed to open %s\n", p);
                        rc = -2;
                        break;
                    }
                }
                cur_id = img_id;
            }
            if (dlen > io_cap) { free(io_buf); io_cap = (size_t)dlen; io_buf = malloc(io_cap); }
            size_t got = 0;
            if (cur_fd >= 0) {
                lseek(cur_fd, (off_t)off, SEEK_SET);
                while (got < dlen) {
                    ssize_t r = read(cur_fd, io_buf + got, (size_t)(dlen - got));
                    if (r <= 0) break;
                    got += (size_t)r;
                }
            }
            if (got < dlen) {
                memset(io_buf + got, 0, (size_t)(dlen - got));
                if (cur_fd < 0 && off == 0 && dlen == 40) {
                    uint32_t *hdr = (uint32_t *)io_buf;
                    hdr[0] = img_id;
                    hdr[1] = 3; // MBN header_vsn_num = 3, image_size = 0 (empty optional EFS)
                }
            }
            kr = usb_write_all(callM, c, io_buf, (size_t)dlen);
            if (kr != 0) { printf("sahara: write data failed kr=0x%x (id=%u off=%llu len=%llu)\n", kr, img_id, (unsigned long long)off, (unsigned long long)dlen); rc = -1; break; }
        } else if (cmd == 4) { // SAHARA_END_IMAGE_TX
            printf("sahara: END_IMAGE_TX image_id=%u status=%u\n", pkt[2], pkt[3]);
            if (pkt[3] != 0) { rc = -3; break; }
            uint32_t done[2] = { 5, 8 };
            usb_write_all(callM, c, (const uint8_t *)done, 8);
        } else if (cmd == 6) { // SAHARA_DONE_RSP
            printf("sahara: DONE_RSP image_tx_status=%u (cur_id=%u)\n", pkt[2], cur_id);
            if (pkt[2] == 1) {
                printf("sahara: ALL IMAGES COMPLETE! Modem booting to operational mode!\n");
                rc = 1;
                break;
            }
            if (cur_id == 21 && g_keep) { printf("sahara: SBL1 done, staying on this connection\n"); cur_id = 0xffffffffu; continue; }
            if (cur_id == 21) {
                printf("sahara: SBL1 done, waiting for SBL1 re-enumeration...\n");
                rc = 0;
                break;
            }
            // Otherwise (status == 0), more images/stages follow on this same USB connection!
        } else {
            printf("sahara: unexpected cmd=%u len=%u p2=%u p3=%u\n", cmd, pkt[1], pkt[2], pkt[3]);
            rc = -4;
            break;
        }
    }

    if (cur_fd >= 0) close(cur_fd);
    free(io_buf);
    callM(c, 1, 0, 0, 0, 0, 0, 0, 0, 0);
    IOServiceClose(c);
    return rc;
}

static void copy_field(char *dst, size_t cap, const uint8_t *src, size_t len) {
    if (len >= cap) len = cap - 1;
    memcpy(dst, src, len);
    dst[len] = '\0';
}

static void write_kv_fd(int fd, const char *k, const char *v) {
    (void)write(fd, k, strlen(k));
    (void)write(fd, "=", 1);
    (void)write(fd, v, strlen(v));
    (void)write(fd, "\n", 1);
}

static void probe_qmi(fn_GetMatching pGetMatching, fn_CallMethod callM) {
    io_iterator_t it = 0;
    pGetMatching(0, IOServiceMatching("IOUSBHostInterface"), &it);
    io_object_t o;
    while (it && (o = IOIteratorNext(it))) {
        CFMutableDictionaryRef p = 0;
        if (IORegistryEntryCreateCFProperties(o, &p, 0, 0) == 0 && p) {
            int vid = get_int(p, "idVendor"), pid = get_int(p, "idProduct"), ifn = get_int(p, "bInterfaceNumber");
            int cls = get_int(p, "bInterfaceClass"), sub = get_int(p, "bInterfaceSubClass"), proto = get_int(p, "bInterfaceProtocol");
            CFRelease(p);
            if (vid == 0x05c6 && pid == 0x9011) {
                io_connect_t c = 0;
                kern_return_t okr = IOServiceOpen(o, mach_task_self_, 0, &c);
                printf("IF %d (cls=%d sub=%d proto=%d): open=0x%x", ifn, cls, sub, proto, okr);
                if (okr == 0 && c) {
                    uint64_t seize = 1;
                    kern_return_t skr = callM(c, 0, &seize, 1, 0, 0, 0, 0, 0, 0);
                    printf(" seize=0x%x", skr);
                    if (skr == 0) {
                        int in_pipe = -1, out_pipe = -1;
                        for (uint64_t pipe = 1; pipe <= 6; pipe++) {
                            uint64_t out5[5] = {0}; uint32_t oc5 = 5;
                            if (callM(c, 5, &pipe, 1, 0, 0, out5, &oc5, 0, 0) == 0) {
                                // out5[0]=direction (0=OUT, 1=IN), out5[1]=number, out5[2]=transferType (2=BULK, 3=INTR), out5[3]=maxPkt
                                printf(" [p%llu:dir=%llu,t=%llu,mps=%llu]", pipe, out5[0], out5[2], out5[3]);
                                if (out5[2] == 2 && out5[0] == 1 && in_pipe < 0) in_pipe = (int)pipe;
                                if (out5[2] == 2 && out5[0] == 0 && out_pipe < 0) out_pipe = (int)pipe;
                            }
                        }
                        if (ifn == 2 && in_pipe > 0 && out_pipe > 0) {
                            // Try AT command on IF 2
                            const char *at = "ATI\r\nAT+CGSN\r\n";
                            uint64_t in7[5] = { (uint64_t)out_pipe, 1000, 1000, 0, 0 };
                            kern_return_t wkr = callM(c, 7, in7, 5, at, strlen(at), 0, 0, 0, 0);
                            uint8_t rx[256] = {0}; size_t rsz = sizeof(rx) - 1;
                            uint64_t in6[5] = { (uint64_t)in_pipe, 1000, 1000, 0, 0 };
                            kern_return_t rkr = (wkr == 0) ? callM(c, 6, in6, 5, 0, 0, 0, 0, rx, &rsz) : wkr;
                            printf(" AT(w=0x%x,r=0x%x,n=%zu)='%.*s'", wkr, rkr, rsz, (int)rsz, (char *)rx);
                        }
                        if (ifn == 5) {
                            // Full QMI DMS + UIM probe on IF 5
                            uint8_t rx[512]; size_t rsz;
                            uint64_t out_s = 0; uint32_t out_sc = 1;
                            // Helper: send QMI frame and read matching response (skipping indications)
                            #define QMI_TXRX(frame, flen, svc_exp, msg_exp) do { \
                                uint64_t io_o[9] = { 0, 0x21, 0x00, 0, (uint64_t)ifn, (flen), (uint64_t)(uintptr_t)(frame), 2000, 5000 }; \
                                callM(c, 12, io_o, 9, (frame), (flen), 0, 0, 0, 0); \
                                rsz = 0; \
                                for (int _t = 0; _t < 15; _t++) { \
                                    size_t _sz = sizeof(rx); memset(rx, 0, sizeof(rx)); \
                                    uint64_t io_i[9] = { 0, 0xa1, 0x01, 0, (uint64_t)ifn, sizeof(rx), (uint64_t)(uintptr_t)rx, 2000, 5000 }; \
                                    if (callM(c, 13, io_i, 9, 0, 0, &out_s, &out_sc, rx, &_sz) == 0 && _sz >= 12) { \
                                        uint16_t _m = (rx[4] == 0) ? (uint16_t)(rx[8] | (rx[9] << 8)) : (uint16_t)(rx[9] | (rx[10] << 8)); \
                                        if (rx[4] == (svc_exp) && _m == (msg_exp)) { rsz = _sz; break; } \
                                    } \
                                    usleep(30000); \
                                } \
                            } while (0)

                            // 0. GPS services: ask for a client, then hand it back
                            static const uint8_t gps[2] = { 0x06, 0x10 };
                            for (int g = 0; g < 2; g++) {
                                uint8_t al[16] = { 0x01, 0x0f, 0, 0, 0, 0, 0, (uint8_t)(5 + g), 0x22, 0, 0x04, 0, 0x01, 0x01, 0, gps[g] };
                                QMI_TXRX(al, 16, 0x00, 0x0022); int res = -1, cid = 0;
                                for (size_t k = 12; k + 5 <= rsz; ) { uint16_t l = (uint16_t)(rx[k+1] | (rx[k+2] << 8)); if (rx[k] == 2 && l >= 4 && k + 7 <= rsz) res = rx[k+3] ? rx[k+5] | (rx[k+6] << 8) : 0; if (rx[k] == 1 && l >= 2) cid = rx[k+4]; k += 3 + l; }
                                printf("\n  %s service: %s (error %d)", g ? "LOC (newer GPS)" : "PDS (older GPS, what iOS 6 speaks)", cid ? "available" : "refused", res);
                                if (cid) { uint8_t rel[17] = { 0x01, 0x10, 0, 0, 0, 0, 0, (uint8_t)(8 + g), 0x23, 0, 0x05, 0, 0x01, 0x02, 0, gps[g], (uint8_t)cid }; QMI_TXRX(rel, 17, 0x00, 0x0023); }
                            }
                            // 1. Allocate DMS client ID (svc 0x02)
                            uint8_t alloc_dms[16] = { 0x01, 0x0f, 0x00, 0x00, 0x00, 0x00, 0x00, 0x01, 0x22, 0x00, 0x04, 0x00, 0x01, 0x01, 0x00, 0x02 };
                            QMI_TXRX(alloc_dms, 16, 0x00, 0x0022);
                            uint8_t dms_cid = 0;
                            if (rsz >= 24) {
                                for (size_t k = 12; k + 5 <= rsz; ) {
                                    uint8_t t = rx[k]; uint16_t l = (uint16_t)(rx[k+1] | (rx[k+2] << 8));
                                    if (t == 0x01 && l >= 2) { dms_cid = rx[k+4]; break; }
                                    k += 3 + l;
                                }
                            }
                            printf("\n  QMI DMS cid=%u (rsz=%zu)\n", dms_cid, rsz);
                            char imei_s[32] = {0}, meid_s[32] = {0}, svn_s[16] = {0}, rev_s[64] = {0};
                            int sim_state = 0;
                            if (dms_cid) {
                                // 2. DMS_GET_DEVICE_SERIAL_NUMBERS (0x0025)
                                uint8_t get_sn[13] = { 0x01, 0x0c, 0x00, 0x00, 0x02, dms_cid, 0x00, 0x01, 0x00, 0x25, 0x00, 0x00, 0x00 };
                                QMI_TXRX(get_sn, 13, 0x02, 0x0025);
                                printf("  DMS_GET_SERIAL_NUMS (rsz=%zu):", rsz);
                                for (size_t k = 13; k + 3 <= rsz; ) {
                                    uint8_t t = rx[k]; uint16_t l = (uint16_t)(rx[k+1] | (rx[k+2] << 8));
                                    if (k + 3 + l > rsz) break;
                                    if (t == 0x11) { copy_field(imei_s, sizeof(imei_s), rx + k + 3, l); printf(" IMEI=%s", imei_s); }
                                    if (t == 0x12) { copy_field(meid_s, sizeof(meid_s), rx + k + 3, l); printf(" MEID=%s", meid_s); }
                                    if (t == 0x13) { copy_field(svn_s, sizeof(svn_s), rx + k + 3, l); printf(" SVN=%s", svn_s); }
                                    k += 3 + l;
                                }
                                printf("\n");
                                // 3. DMS_GET_DEVICE_REV_ID (0x0023)
                                uint8_t get_rev[13] = { 0x01, 0x0c, 0x00, 0x00, 0x02, dms_cid, 0x00, 0x02, 0x00, 0x23, 0x00, 0x00, 0x00 };
                                QMI_TXRX(get_rev, 13, 0x02, 0x0023);
                                printf("  DMS_GET_REV_ID (rsz=%zu):", rsz);
                                for (size_t k = 13; k + 3 <= rsz; ) {
                                    uint8_t t = rx[k]; uint16_t l = (uint16_t)(rx[k+1] | (rx[k+2] << 8));
                                    if (k + 3 + l > rsz) break;
                                    if (t == 0x01) { copy_field(rev_s, sizeof(rev_s), rx + k + 3, l); printf(" REV=%s", rev_s); }
                                    k += 3 + l;
                                }
                                printf("\n");
                                // Release DMS CID
                                uint8_t rel_dms[17] = { 0x01, 0x10, 0x00, 0x00, 0x00, 0x00, 0x00, 0x02, 0x23, 0x00, 0x05, 0x00, 0x01, 0x02, 0x00, 0x02, dms_cid };
                                QMI_TXRX(rel_dms, 17, 0x00, 0x0023);
                            }
                            // 4. Allocate UIM client ID (svc 0x0b) & check SIM card status (0x002f)
                            uint8_t alloc_uim[16] = { 0x01, 0x0f, 0x00, 0x00, 0x00, 0x00, 0x00, 0x03, 0x22, 0x00, 0x04, 0x00, 0x01, 0x01, 0x00, 0x0b };
                            QMI_TXRX(alloc_uim, 16, 0x00, 0x0022);
                            uint8_t uim_cid = 0;
                            if (rsz >= 24) {
                                for (size_t k = 12; k + 5 <= rsz; ) {
                                    uint8_t t = rx[k]; uint16_t l = (uint16_t)(rx[k+1] | (rx[k+2] << 8));
                                    if (t == 0x01 && l >= 2) { uim_cid = rx[k+4]; break; }
                                    k += 3 + l;
                                }
                            }
                            if (uim_cid) {
                                uint8_t get_sim[13] = { 0x01, 0x0c, 0x00, 0x00, 0x0b, uim_cid, 0x00, 0x01, 0x00, 0x2f, 0x00, 0x00, 0x00 };
                                QMI_TXRX(get_sim, 13, 0x0b, 0x002f);
                                printf("  UIM_GET_CARD_STATUS (cid=%u rsz=%zu):", uim_cid, rsz);
                                for (size_t k = 13; k + 3 <= rsz; ) {
                                    uint8_t t = rx[k]; uint16_t l = (uint16_t)(rx[k+1] | (rx[k+2] << 8));
                                    if (k + 3 + l > rsz) break;
                                    if (t == 0x10 && l >= 12) {
                                        sim_state = rx[k+3+9];
                                        printf(" num_cards=%u card_state=%u", rx[k+3+8], sim_state);
                                    }
                                    k += 3 + l;
                                }
                                printf("\n");
                                uint8_t rel_uim[17] = { 0x01, 0x10, 0x00, 0x00, 0x00, 0x00, 0x00, 0x04, 0x23, 0x00, 0x05, 0x00, 0x01, 0x02, 0x00, 0x0b, uim_cid };
                                QMI_TXRX(rel_uim, 17, 0x00, 0x0023);
                            }
                            if (imei_s[0]) {
                                int bfd = open("/private/var/tmp/skeuse_bbd_info.txt", O_WRONLY | O_CREAT | O_TRUNC, 0644);
                                if (bfd >= 0) {
                                    write_kv_fd(bfd, "IMEI", imei_s);
                                    write_kv_fd(bfd, "MEID", meid_s);
                                    write_kv_fd(bfd, "SVN", svn_s);
                                    write_kv_fd(bfd, "REV", rev_s);
                                    write_kv_fd(bfd, "SIM_STATE", sim_state == 1 ? "1" : "0");
                                    close(bfd);
                                }
                            }
                            #undef QMI_TXRX
                        }
                        callM(c, 1, 0, 0, 0, 0, 0, 0, 0, 0);
                    }
                    IOServiceClose(c);
                }
                printf("\n");
            }
        }
        IOObjectRelease(o);
    }
    if (it) IOObjectRelease(it);
}

extern void CFShow(CFTypeRef);
static void show(fn_GetMatching gm, const char *when) { /* the kernel's own view of the modem's USB port */
    static const char *cls[] = { "AppleUSBHSICPort", "AppleUSBHSICDevice", "AppleBaseband" };
    dprintf(2, "######## %s\n", when);
    for (int i = 0; i < 3; i++) { io_iterator_t it = 0; gm(0, IOServiceMatching(cls[i]), &it); io_object_t o;
        while (it && (o = IOIteratorNext(it))) { CFMutableDictionaryRef p = 0; dprintf(2, "== %s\n", cls[i]);
            if (!IORegistryEntryCreateCFProperties(o, &p, 0, 0) && p) { CFShow(p); CFRelease(p); } IOObjectRelease(o); }
        if (it) IOObjectRelease(it); }
}
/* print every change of the modem's status lines for `ms` milliseconds */
static void poll_lines(fn_CallMethod callM, io_connect_t bbc, fn_GetMatching gm, int ms) {
    static const struct { uint32_t sel; const char *n; } L[] = { {4,"reset"}, {16,"pmuext"}, {21,"diag"}, {22,"efsdone"}, {23,"resetreq"} };
    extern uint64_t mach_absolute_time(void); /* 24 MHz on A8 */
    io_iterator_t it = 0; gm(0, IOServiceMatching("AppleUSBHSICDevice"), &it); io_object_t h = it ? IOIteratorNext(it) : 0;
    long last[6] = { -9, -9, -9, -9, -9, -9 }; uint64_t t0 = mach_absolute_time(), t; int n = 0;
    while ((t = (mach_absolute_time() - t0) / 24000) < (uint64_t)ms) {
        long now[6]; n++;
        for (int i = 0; i < 5; i++) { uint64_t v = 0; uint32_t c = 1; kern_return_t k = callM(bbc, L[i].sel, 0, 0, 0, 0, &v, &c, 0, 0); now[i] = k ? -1 : (long)v; }
        CFMutableDictionaryRef p = 0; now[5] = -1;
        if (h && !IORegistryEntryCreateCFProperties(h, &p, 0, 0) && p) { now[5] = get_int(p, "CurrentState"); CFRelease(p); }
        if (memcmp(now, last, sizeof now)) { printf("  +%5llu ms reset=%ld pmuext=%ld diag=%ld efsdone=%ld resetreq=%ld hsic=%ld\n", t, now[0], now[1], now[2], now[3], now[4], now[5]); memcpy(last, now, sizeof now); }
        usleep(500);
    }
    printf("  (%d samples)\n", n); fflush(stdout);
}
static void start_hsic(fn_SetProp pSetProp, CFTypeRef *pkTrue, const char *what) { /* makes the phone look for the modem on its internal USB link (again) */
    io_service_t hsic = IOServiceGetMatchingService(0, IOServiceMatching("AppleUSBHSICDevice"));
    if (!hsic || !pkTrue || !pSetProp) { printf("sahara: no HSIC port\n"); return; }
    CFStringRef k = CFStringCreateWithCString(0, what, 0x08000100);
    printf("sahara: %s -> 0x%x\n", what, pSetProp(hsic, k, *pkTrue));
    CFRelease(k); IOObjectRelease(hsic);
}

/* --status: asks the running modem about its factory data over its diagnostic port. Every entry only reads.
   Never add security command 7 (NV backup) or 8 (NV restore), nor factory commands 0x15 and up (backup/restore): they write. */
static size_t hdlc(uint8_t *o, const uint8_t *d, size_t n) {
    uint16_t c = 0xffff; size_t k = 0;
    for (size_t i = 0; i < n; i++) { c ^= d[i]; for (int b = 0; b < 8; b++) c = (c & 1) ? (c >> 1) ^ 0x8408 : c >> 1; }
    c = ~c; uint8_t t[2] = { (uint8_t)c, (uint8_t)(c >> 8) };
    for (size_t i = 0; i < n + 2; i++) { uint8_t v = i < n ? d[i] : t[i - n]; if (v == 0x7d || v == 0x7e) { o[k++] = 0x7d; v ^= 0x20; } o[k++] = v; }
    o[k++] = 0x7e; return k;
}
static void ask_status(fn_GetMatching gm, fn_CallMethod callM) {
    static const struct { const char *what; uint8_t n, b[6]; } Q[] = {
        { "ping", 1, { 0x7b } },
        { "firmware version", 1, { 0x00 } },
        { "factory calibration status", 4, { 0x4b, 0xfb, 0x38, 0 } },
        { "radio calibration check", 4, { 0x4b, 0xfd, 0x30, 0 } },
        { "manifest status (calibration/provisioning)", 6, { 0x4b, 0xfd, 0x0c, 0, 0x0c, 0 } },
        { "calibration backup check", 6, { 0x4b, 0xfd, 0x0c, 0, 0x0d, 0 } },
    };
    uint8_t self[8]; if (hdlc(self, (const uint8_t *)"\x00", 1) != 4 || self[1] != 0x78 || self[2] != 0xf0) { printf("frame self-test failed\n"); return; } /* known frame: 00 78 f0 7e */
    io_iterator_t it = 0; gm(0, IOServiceMatching("IOUSBHostInterface"), &it); io_object_t o;
    while (it && (o = IOIteratorNext(it))) {
        CFMutableDictionaryRef p = 0; int ok = 0, ifn = -1;
        if (IORegistryEntryCreateCFProperties(o, &p, 0, 0) == 0 && p) { ifn = get_int(p, "bInterfaceNumber"); ok = get_int(p, "idProduct") == 0x9011 && ifn == 0; CFRelease(p); }
        io_connect_t c = 0; uint64_t one = 1;
        if (ok && IOServiceOpen(o, mach_task_self_, 0, &c) == 0 && callM(c, 0, &one, 1, 0, 0, 0, 0, 0, 0) == 0) {
            uint64_t in = 0, out = 0;
            for (uint64_t q = 1; q <= 3; q++) { uint64_t v[5] = { 0 }; uint32_t n = 5; if (callM(c, 5, &q, 1, 0, 0, v, &n, 0, 0) == 0 && v[2] == 2) { if (v[0]) in = q; else out = q; } }
            for (size_t i = 0; in && out && i < sizeof Q / sizeof *Q; i++) {
                uint8_t f[40], r[2048]; memset(f, 0x7e, 4); size_t n = 4 + hdlc(f + 4, Q[i].b, Q[i].n); /* Apple leads with 0x7e too */ uint64_t w[5] = { out, 1000, 1000, 0, 0 }, rd[5] = { in, 1500, 1500, 0, 0 };
                printf("IF%d %s: ", ifn, Q[i].what);
                kern_return_t k = callM(c, 7, w, 5, f, n, 0, 0, 0, 0); if (k) { printf("write failed (0x%x)\n", k); break; }
                for (int t = 0; t < 3; t++) { n = sizeof r; k = callM(c, 6, rd, 5, 0, 0, 0, 0, r, &n); if (!k) break; }
                if (k) { printf("sent, no answer (0x%x)\n", k); continue; }
                for (size_t j = 0; j < n && j < 96; j++) printf("%02x", r[j]);
                printf(" (%zu bytes)\n", n);
            }
        }
        if (c) IOServiceClose(c);
        IOObjectRelease(o);
    }
}

/* --gps SECONDS: asks the modem's own GPS for a fix with the commands iOS 6's locationd uses, then puts the settings back.
   Prints satellite counts and fix state only: positions stay out of the output on purpose. */
typedef struct { fn_CallMethod call; io_connect_t c; uint64_t ifn; uint8_t cid, tx; uint8_t rx[4096]; size_t n; } Qmi;
static int qmi_recv(Qmi *q) { uint64_t v = 0, r[9] = { 0, 0xa1, 1, 0, q->ifn, sizeof q->rx, (uint64_t)(uintptr_t)q->rx, 300, 300 }; uint32_t k = 1; q->n = sizeof q->rx; memset(q->rx, 0, sizeof q->rx);
    if (q->call(q->c, 13, r, 9, 0, 0, &v, &k, q->rx, &q->n) || q->n < 12) { q->n = 0; return 0; } size_t want = 1u + (q->rx[1] | q->rx[2] << 8); if (want < q->n) q->n = want; return 1; }
static const uint8_t *qmi_tlv(Qmi *q, uint8_t t, uint16_t *len) { for (size_t k = q->rx[4] ? 13 : 12; k + 3 <= q->n; ) { uint16_t l = (uint16_t)(q->rx[k+1] | q->rx[k+2] << 8); if (k + 3 + l > q->n) break; if (q->rx[k] == t) { *len = l; return q->rx + k + 3; } k += 3u + l; } return 0; }
static int qmi_ask(Qmi *q, uint8_t svc, uint16_t msg, const uint8_t *tlv, uint8_t tl) { /* 0 = ok, else the modem's error number, -1 = no answer */
    uint8_t f[128] = { 1, 0, 0, 0, svc, svc ? q->cid : 0, 0, ++q->tx ? q->tx : ++q->tx }; size_t k = svc ? 9 : 8; if (tl > sizeof f - 13) return -1;
    f[k++] = (uint8_t)msg; f[k++] = (uint8_t)(msg >> 8); f[k++] = tl; f[k++] = 0; memcpy(f + k, tlv, tl); k += tl; f[1] = (uint8_t)(k - 1);
    uint64_t w[9] = { 0, 0x21, 0, 0, q->ifn, k, (uint64_t)(uintptr_t)f, 1000, 1000 }; if (q->call(q->c, 12, w, 9, f, k, 0, 0, 0, 0)) return -1;
    for (int i = 0; i < 25; i++) { if (qmi_recv(q) && q->rx[4] == svc && q->rx[7] == q->tx && (q->rx[6] & 4) == 0) { uint16_t l; const uint8_t *r = qmi_tlv(q, 2, &l); return r && l >= 4 && r[0] ? r[2] | r[3] << 8 : 0; } usleep(40000); } return -1; }
static void dump_reply(Qmi *q, const char *what, int e) { printf("  %-24s error %d:", what, e); for (size_t k = q->rx[4] ? 13 : 12; !e && k < q->n && k < 60; k++) printf(" %02x", q->rx[k]); printf("\n"); }
static int nmea_field(const char *s, int n, char *o, size_t z) { while (n && *s) if (*s++ == ',') n--; size_t i = 0; while (*s && *s != ',' && *s != '*' && *s != '\r' && i + 1 < z) o[i++] = *s++; o[i] = 0; return i ? atoi(o) : -1; }
static int qmi_open(Qmi *q, fn_GetMatching gm, fn_CallMethod callM) { /* the modem's spare QMI port, not the one locationd uses */
    q->call = callM; q->c = 0; io_iterator_t it = 0; gm(0, IOServiceMatching("IOUSBHostInterface"), &it); io_object_t o;
    while (!q->c && it && (o = IOIteratorNext(it))) { CFMutableDictionaryRef p = 0; int ok = 0; if (IORegistryEntryCreateCFProperties(o, &p, 0, 0) == 0 && p) { q->ifn = (uint64_t)get_int(p, "bInterfaceNumber"); ok = get_int(p, "idProduct") == 0x9011 && q->ifn == 5; CFRelease(p); }
        uint64_t one = 1; if (ok && IOServiceOpen(o, mach_task_self_, 0, &q->c) == 0 && callM(q->c, 0, &one, 1, 0, 0, 0, 0, 0, 0)) { IOServiceClose(q->c); q->c = 0; } IOObjectRelease(o); }
    if (it) IOObjectRelease(it);
    return q->c != 0;
}
/* is there a SIM card? Only asks. The status bar reads the answer (tweak/layout.m): "1" yes, "0" no, no file = the modem did not say.
   com.doublesix.sim runs this every 30 s, so a card put in later is noticed; the file only changes when the answer does */
#define SIM_FILE "/private/var/run/doublesix_sim"
static void do_sim(fn_GetMatching gm, fn_CallMethod callM) {
    static Qmi q; int card = -1; uint16_t l; const uint8_t *r; const uint8_t al[4] = { 1, 1, 0, 0x0b };
    if (qmi_open(&q, gm, callM)) {
        if (!qmi_ask(&q, 0, 0x22, al, 4) && (r = qmi_tlv(&q, 1, &l)) && l >= 2) {
            q.cid = r[1]; if (!qmi_ask(&q, 0x0b, 0x2f, 0, 0) && (r = qmi_tlv(&q, 0x10, &l)) && l >= 10) card = r[8] && r[9] == 1;
            const uint8_t rel[5] = { 1, 2, 0, 0x0b, q.cid }; qmi_ask(&q, 0, 0x23, rel, 5);
        }
        callM(q.c, 1, 0, 0, 0, 0, 0, 0, 0, 0); IOServiceClose(q.c);
    }
    printf("sim: card %d\n", card); if (card < 0) { unlink(SIM_FILE); return; }
    char now = card ? '1' : '0', was = 0; int fd = open(SIM_FILE, O_RDWR | O_CREAT, 0644); if (fd < 0) return;
    if (read(fd, &was, 1) != 1 || was != now) { lseek(fd, 0, SEEK_SET); (void)write(fd, &now, 1); } close(fd);
}
static void do_gps(fn_GetMatching gm, fn_CallMethod callM, int secs) {
    char t[16]; if (nmea_field("$GPGGA,1,2,N,3,W,1,07,0.9*00", 7, t, sizeof t) != 7 || nmea_field("$GPGSV,1,1,,05*", 4, t, sizeof t) != 5) { printf("parser self-test failed\n"); return; }
    static Qmi q; if (!qmi_open(&q, gm, callM)) { printf("gps: modem not running or its QMI port is busy\n"); return; }
    uint16_t l; const uint8_t *r; { const uint8_t ad[4] = { 1, 1, 0, 2 }; if (!qmi_ask(&q, 0, 0x22, ad, 4) && (r = qmi_tlv(&q, 1, &l)) && l >= 2) { q.cid = r[1]; int m = qmi_ask(&q, 2, 0x2d, 0, 0); dump_reply(&q, "radio operating mode", m); const uint8_t rd[5] = { 1, 2, 0, 2, q.cid }; qmi_ask(&q, 0, 0x23, rd, 5); } }
    const uint8_t al[4] = { 1, 1, 0, 6 }; int e = qmi_ask(&q, 0, 0x22, al, 4); r = qmi_tlv(&q, 1, &l); if (e || !r || l < 2) { printf("gps: service refused (%d)\n", e); return; } q.cid = r[1];
    uint8_t oldsvc = 1, oldauto = 0, olddef[13] = { 1, 10, 0 }; int havedef = 0;
    e = qmi_ask(&q, 6, 0x36, 0, 0); dump_reply(&q, "version", e);
    e = qmi_ask(&q, 6, 0x20, 0, 0); dump_reply(&q, "service state", e); if (!e && (r = qmi_tlv(&q, 1, &l)) && l) oldsvc = r[0];
    e = qmi_ask(&q, 6, 0x29, 0, 0); dump_reply(&q, "default session", e); if (!e && (r = qmi_tlv(&q, 1, &l)) && l == 10) { memcpy(olddef + 3, r, 10); havedef = 1; }
    e = qmi_ask(&q, 6, 0x30, 0, 0); dump_reply(&q, "auto tracking", e); int haveauto = !e && (r = qmi_tlv(&q, 1, &l)) && l; if (haveauto) oldauto = r[0];
    if (secs > 0 && havedef && haveauto) {
        const uint8_t ev[12] = { 0x10, 1, 0, 1, 0x12, 1, 0, 1, 0x16, 1, 0, 1 }, on[4] = { 1, 1, 0, 1 }, sess[13] = { 1, 10, 0, 0, 255, 1, 0, 0, 0, 50, 0, 0, 0 }; /* standalone, 255 s, every 1 s, 50 m */
        e = qmi_ask(&q, 6, 0x01, ev, 12); dump_reply(&q, "set event report", e);
        if (!oldsvc) { e = qmi_ask(&q, 6, 0x21, on, 4); dump_reply(&q, "service on", e); }
        e = qmi_ask(&q, 6, 0x2a, sess, 13); dump_reply(&q, "set session", e);
        e = qmi_ask(&q, 6, 0x31, on, 4); dump_reply(&q, "start tracking", e);
        time_t t0 = time(0), last = t0; int nm = 0, ind = 0, snr[256] = { 0 }, seen = 0, used = 0, fix = 0, best = 0; char hdop[12] = "", hour[12] = "";
        while (time(0) - t0 < secs) {
            if (!qmi_recv(&q)) usleep(50000);
            else if (q.rx[4] == 6 && (q.rx[6] & 4)) { uint16_t m = (uint16_t)(q.rx[9] | q.rx[10] << 8); if (++ind <= 4) { printf("  report 0x%04x tlvs:", m); for (size_t k = 13; k + 3 <= q.n; k += 3u + (q.rx[k+1] | q.rx[k+2] << 8)) printf(" %02x(%d)", q.rx[k], q.rx[k+1] | q.rx[k+2] << 8); printf("\n"); }
                for (uint8_t ty = 0x10; ty <= 0x11; ty++) if ((r = qmi_tlv(&q, ty, &l)) && m == 1) { char z[512]; size_t c2 = l < sizeof z - 1 ? l : sizeof z - 1; memcpy(z, r, c2); z[c2] = 0; char *s = memchr(z, '$', c2); if (!s || strlen(s) < 8) continue; nm++; if (nm <= 6 && !best) { nmea_field(s, 6, t, sizeof t); if (memcmp(s + 3, "GGA", 3) || atoi(t) == 0) printf("  %.6s, %zu chars, %d empty fields\n", s, strlen(s), ({ int k = 0; for (char *u = s; u[0] && u[1]; u++) k += u[0] == ',' && (u[1] == ',' || u[1] == '*'); k; })); }
                    if (!memcmp(s + 3, "GSV", 3)) { seen = nmea_field(s, 3, t, sizeof t); for (int i = 0; i < 4; i++) { int id = nmea_field(s, 4 + 4 * i, t, sizeof t), d = nmea_field(s, 7 + 4 * i, t, sizeof t); if (id > 0 && id < 256) snr[id] = d > 0 ? d : 0; } }
                    if (!memcmp(s + 3, "GGA", 3)) { fix = nmea_field(s, 6, t, sizeof t); used = nmea_field(s, 7, t, sizeof t); nmea_field(s, 8, hdop, sizeof hdop); nmea_field(s, 1, hour, 7); if (fix > best) best = fix; } } }
            if (time(0) - last >= 10) { last = time(0); int h = 0, mx = 0; for (int i = 0; i < 256; i++) { h += snr[i] > 0; if (snr[i] > mx) mx = snr[i]; } printf("  %3lds: reports %d, nmea %d, satellites listed %d, heard %d (strongest %d dB-Hz), used %d, fix %d, hdop %s, utc %s\n", (long)(last - t0), ind, nm, seen, h, mx, used, fix, hdop, hour); fflush(stdout); }
        }
        e = qmi_ask(&q, 6, 0x44, 0, 0); printf("  engine state (error %d):", e); for (size_t k = 13; !e && k + 3 <= q.n; ) { int z = q.rx[k+1] | q.rx[k+2] << 8; printf(" %02x[%d]", q.rx[k], z); if (z <= 4 && k + 3 + (size_t)z <= q.n) { printf("="); for (int j = 0; j < z; j++) printf("%02x", q.rx[k + 3 + (size_t)j]); } k += 3u + (size_t)z; } printf("\n");
        uint8_t back[4] = { 1, 1, 0, oldauto }; e = qmi_ask(&q, 6, 0x31, back, 4); dump_reply(&q, "tracking restored", e);
        e = qmi_ask(&q, 6, 0x2a, olddef, 13); dump_reply(&q, "session restored", e);
        if (!oldsvc) { back[3] = 0; e = qmi_ask(&q, 6, 0x21, back, 4); dump_reply(&q, "service restored", e); }
        printf("gps: %s\n", best > 0 ? "FIX" : "no fix");
    }
    const uint8_t rel[5] = { 1, 2, 0, 6, q.cid }; qmi_ask(&q, 0, 0x23, rel, 5); callM(q.c, 1, 0, 0, 0, 0, 0, 0, 0, 0); IOServiceClose(q.c);
}

int main(int argc, char **argv) {
    setvbuf(stdout, 0, _IONBF, 0);
    pCFNum = dlsym(RTLD_DEFAULT, "CFNumberGetValue");
    fn_GetMatching pGetMatching = dlsym(RTLD_DEFAULT, "IOServiceGetMatchingServices");
    fn_CallMethod callM = dlsym(RTLD_DEFAULT, "IOConnectCallMethod");
    fn_SetProp pSetProp = dlsym(RTLD_DEFAULT, "IORegistryEntrySetCFProperty");
    CFTypeRef *pkTrue = dlsym(RTLD_DEFAULT, "kCFBooleanTrue");

    int do_list = 0, no_reset = 0, do_qmi = 0, do_status = 0, do_simq = 0, gps_secs = -1, do_boot = 0;
    const char *mad_cmd = NULL;
    const char *sock_path = "/private/var/tmp/skeuse_mad10.sock";
    for (int i = 1; i < argc; i++) {
        if (strcmp(argv[i], "--list") == 0) do_list = 1;
        if (strcmp(argv[i], "--ecid") == 0) return print_ecid();
        if (strcmp(argv[i], "--id") == 0) g_id = 1;
        if (strcmp(argv[i], "--poll") == 0) g_poll = 1;
        if (strcmp(argv[i], "--warm") == 0) g_warm = 1;
        if (strcmp(argv[i], "--ready") == 0) g_ready = 1;
        if (strcmp(argv[i], "--keep") == 0) g_keep = 1;
        if (strcmp(argv[i], "--seed") == 0) g_seed = 1;
        if (strcmp(argv[i], "--show") == 0) g_show = 1;
        if (strcmp(argv[i], "--restore") == 0) g_restore = 1;
        if (strcmp(argv[i], "--bounce") == 0) g_bounce = 1;
        if (strcmp(argv[i], "--no-reset") == 0) no_reset = 1;
        if (strcmp(argv[i], "--qmi") == 0) do_qmi = 1;
        if (strcmp(argv[i], "--status") == 0) do_status = 1;
        if (strcmp(argv[i], "--sim") == 0) do_simq = 1;
        if (strcmp(argv[i], "--gps") == 0) gps_secs = i + 1 < argc ? atoi(argv[i + 1]) : 0;
        if (strcmp(argv[i], "--boot") == 0) do_boot = 1;
        if (strcmp(argv[i], "--mad") == 0 && i + 1 < argc) mad_cmd = argv[++i];
        if (strcmp(argv[i], "--akd") == 0) { sock_path = "/private/var/mobile/Library/Caches/skeuse_akd10.sock"; mad_cmd = "fetch"; }
    }
    if (mad_cmd) {
        int (*pSocket)(int, int, int) = dlsym(RTLD_DEFAULT, "socket");
        int (*pConnect)(int, const void *, uint32_t) = dlsym(RTLD_DEFAULT, "connect");
        int s = pSocket ? pSocket(1 /*AF_UNIX*/, 1 /*SOCK_STREAM*/, 0) : -1;
        if (s < 0) { printf("sock: socket failed\n"); return 1; }
        struct { uint8_t len; uint8_t fam; char path[104]; } sa;
        memset(&sa, 0, sizeof(sa));
        sa.len = sizeof(sa); sa.fam = 1;
        memcpy(sa.path, sock_path, strlen(sock_path) + 1);
        if (pConnect(s, &sa, sizeof(sa)) != 0) { printf("sock: connect %s failed\n", sock_path); close(s); return 1; }
        (void)write(s, mad_cmd, strlen(mad_cmd));
        (void)write(s, "\n", 1);
        char buf[1024];
        ssize_t n;
        while ((n = read(s, buf, sizeof(buf) - 1)) > 0) { buf[n] = '\0'; printf("%s", buf); }
        close(s);
        return 0;
    }
    if (gps_secs >= 0) { do_gps(pGetMatching, callM, gps_secs); return 0; }
    if (do_status) { ask_status(pGetMatching, callM); return 0; }
    if (do_simq) { do_sim(pGetMatching, callM); return 0; }
    if (do_qmi) {
        probe_qmi(pGetMatching, callM);
        return 0;
    }
    if (do_list) {
        printf("sahara: current IOUSBHostInterface list:\n");
        list_usb(pGetMatching);
        return 0;
    }

    if (do_boot) {
        // If 0x05c6:0x9011 is already enumerated, skip Sahara and just refresh QMI info
        int already_up = 0;
        io_iterator_t it0 = 0;
        pGetMatching(0, IOServiceMatching("IOUSBHostInterface"), &it0);
        io_object_t o0;
        while (it0 && (o0 = IOIteratorNext(it0))) {
            CFMutableDictionaryRef p0 = 0;
            if (IORegistryEntryCreateCFProperties(o0, &p0, 0, 0) == 0 && p0) {
                if (get_int(p0, "idVendor") == 0x05c6 && get_int(p0, "idProduct") == 0x9011) already_up = 1;
                CFRelease(p0);
            }
            IOObjectRelease(o0);
        }
        if (it0) IOObjectRelease(it0);
        if (already_up) {
            printf("sahara: 0x05c6:0x9011 already operational, refreshing QMI info\n");
            probe_qmi(pGetMatching, callM);
            return 0;
        }
    }

    // skeuse_bbd powers the modem at boot; loading before it's done gets the firmware reset away.
    // Wait until its socket accepts (the file can be stale: /var/run survives reboots).
    if (do_boot) {
        int (*pSocket)(int, int, int) = dlsym(RTLD_DEFAULT, "socket");
        int (*pConnect)(int, const void *, uint32_t) = dlsym(RTLD_DEFAULT, "connect");
        struct { uint8_t len; uint8_t fam; char path[104]; } sa;
        memset(&sa, 0, sizeof(sa));
        sa.len = sizeof(sa); sa.fam = 1;
        memcpy(sa.path, "/private/var/run/skeuse_bbd.sock", sizeof "/private/var/run/skeuse_bbd.sock");
        for (int t = 0; t < 90 && pSocket && pConnect; t++) {
            int fd = pSocket(1, 1, 0);
            int ok = fd >= 0 && pConnect(fd, &sa, sizeof(sa)) == 0;
            if (fd >= 0) close(fd);
            if (ok) { printf("sahara: skeuse_bbd ready after %ds\n", t); break; }
            sleep(1);
        }
    }
    // 1. Pulse BB_SEL_RESET_MODEM (sel 0) for a clean Sahara session
    io_service_t bb = IOServiceGetMatchingService(0, IOServiceMatching("AppleBaseband"));
    io_connect_t bbc = 0;
    if (!no_reset && bb && IOServiceOpen(bb, mach_task_self_, 0, &bbc) == 0) {
        callM(bbc, 5, 0, 0, 0, 0, 0, 0, 0, 0);
        kern_return_t rkr = callM(bbc, g_warm ? 0 : 7 /* power cycle: after a warm reset the modem wants to dump its last crash instead of loading */, 0, 0, 0, 0, 0, 0, 0, 0);
        printf("sahara: resetModem -> 0x%x\n", rkr);
        if (g_poll) { printf("after reset:\n"); poll_lines(callM, bbc, pGetMatching, 1000); } else usleep(1000000);
        uint64_t on = 1;
        callM(bbc, 1, &on, 1, 0, 0, 0, 0, 0, 0);
        if (g_poll) { printf("after radio on:\n"); poll_lines(callM, bbc, pGetMatching, 1000); } else usleep(500000);
    }
    if (g_ready && bbc) { /* driver call 15 "HSIC ready": the iPhone 6 has a pin for it (function-hsic_ready) */
        uint64_t on = 1; printf("sahara: HSIC ready -> 0x%x\n", callM(bbc, 15, &on, 1, 0, 0, 0, 0, 0, 0)); usleep(20000);
    }
    start_hsic(pSetProp, pkTrue, "StartDevice");

    if (g_bounce) { /* control: does stop + start bring back a modem that is known to be waiting? */
        usleep(1500000); list_usb(pGetMatching); start_hsic(pSetProp, pkTrue, "StopDevice"); usleep(300000); list_usb(pGetMatching);
        start_hsic(pSetProp, pkTrue, "StartDevice"); usleep(1500000); list_usb(pGetMatching);
    }
    // 2. Wait for 0x05c6:0x9008 interface 0
    for (int stage = 1; stage <= 3; stage++) {
        io_connect_t c = 0;
        for (int t = 0; t < 50 && !c; t++) {
            io_iterator_t it = 0;
            pGetMatching(0, IOServiceMatching("IOUSBHostInterface"), &it);
            io_object_t o;
            while (it && (o = IOIteratorNext(it))) {
                CFMutableDictionaryRef p = 0;
                if (IORegistryEntryCreateCFProperties(o, &p, 0, 0) == 0 && p) {
                    int vid = get_int(p, "idVendor"), pid = get_int(p, "idProduct"), ifn = get_int(p, "bInterfaceNumber");
                    CFRelease(p);
                    if (vid == 0x05c6 && pid == 0x9008 && ifn == 0) {
                        if (IOServiceOpen(o, mach_task_self_, 0, &c) == 0) { IOObjectRelease(o); break; }
                    }
                }
                IOObjectRelease(o);
            }
            if (it) IOObjectRelease(it);
            if (!c) usleep(100000);
        }
        if (!c) {
            printf("sahara: stage %d: 0x05c6:0x9008 not found. Current USB:\n", stage);
            list_usb(pGetMatching);
            break;
        }
        printf("sahara: === STAGE %d ===\n", stage);
        if (stage == 1 && g_show) show(pGetMatching, "before");
        int rc = run_sahara_session(callM, c);
        if (stage == 1 && g_poll) poll_lines(callM, bbc, pGetMatching, 6000);
        if (stage == 1 && g_show) { usleep(1000000); show(pGetMatching, "after stage 1"); }
        printf("sahara: stage %d rc=%d; sleeping 1.5s to inspect re-enumeration...\n", stage, rc);
        usleep(1000000); list_usb(pGetMatching);
        if (rc >= 1) break;
        if (rc < 0) break;
        if (g_bounce) {
        start_hsic(pSetProp, pkTrue, "StopDevice"); usleep(300000); list_usb(pGetMatching);
        start_hsic(pSetProp, pkTrue, "StartDevice"); usleep(1500000);
        } list_usb(pGetMatching);
    }

    if (do_boot) {
        usleep(1000000);
        probe_qmi(pGetMatching, callM);
    }

    if (bbc) { callM(bbc, 6, 0, 0, 0, 0, 0, 0, 0, 0); IOServiceClose(bbc); }
    if (bb) IOObjectRelease(bb);
    return 0;
}
