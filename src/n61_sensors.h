/* iPhone 6 sensors, from Apple's iOS 10.2.1 plug-in: settings file by module maker (H6ISPSetfileSelector), modes from h6ispOutputPreset_IMX237/_IMX190. */
/* N61_PRESET_TYPE */

static void pick_setfile(uint32_t ch, uint16_t *sensor, uint16_t mod_id, char name[16]) {
    unsigned v = mod_id >> 4;
    if (*sensor != 0x237 && *sensor != 0x190) {
        h6log("[h6isp] WARN: ch=%u unknown sensor 0x%04x, using the iPhone 6 default\n", ch, *sensor);
        *sensor = ch ? 0x190 : 0x237;
    }
    unsigned id = *sensor == 0x237 ? (v == 3 ? 8423 : v == 2 ? 8422 : 8421) : (v == 2 ? 1422 : 1421);
    snprintf(name, 16, "%u.bin", id);
}

/* Apple's plain 30 fps modes (15 in low light), whole sensor, scaler only. Mode 5 (120-240 fps) is dark indoors, and the ISP hung on the switch from it to mode 7. */
static void choose_isp_preset(uint32_t sensor, uint32_t w, uint32_t h, H6ISPPreset *p) {
    /*                               cfg  no FES                 scaler crop */
    static const H6ISPPreset r43  = { 0, 0, 0, 0, 0, 0, 0, 0,  0,  0, 3264, 2448},   /* rear, also photos */
                             r169 = {10, 0, 0, 0, 0, 0, 0, 0,  0,  0, 3264, 1836},
                             f43  = { 1, 0, 0, 0, 0, 0, 0, 0, 48,  4, 1280,  960},
                             f169 = { 1, 0, 0, 0, 0, 0, 0, 0,  0, 96, 1376,  776};
    int wide = w * 100 > h * 155;
    *p = sensor == 0x237 ? (wide ? r169 : r43) : (wide ? f169 : f43);
}
