/* Settings: iOS 6 saves a text field only when editing ends, and tapping a button does not end it. A button that then closes Settings (BlueTweety's "Apply Changes") loses the text.
 * End editing before any button of a settings page does its work. */
#include <string.h>
#include <stdint.h>
extern void *objc_getClass(const char *), *sel_registerName(const char *), *class_getInstanceMethod(void *, void *), *method_setImplementation(void *, void *), *objc_msgSend(void *, void *, ...);
extern const char *_dyld_get_image_name(uint32_t);
#define S sel_registerName
static void *(*real_button)(void *, void *, void *);
static void *button(void *s, void *c, void *spec) { objc_msgSend(objc_msgSend(s, S("view")), S("endEditing:"), 1); return real_button(s, c, spec); }
__attribute__((constructor)) static void init(void) {
    const char *exe = _dyld_get_image_name(0); if (!exe || !strstr(exe, "/Preferences.app/")) return;
    void *c = objc_getClass("PSListController"), *m = c ? class_getInstanceMethod(c, S("performButtonActionForSpecifier:")) : 0;
    if (m) { real_button = (void *(*)(void *, void *, void *))method_setImplementation(m, (void *)button); }
}
