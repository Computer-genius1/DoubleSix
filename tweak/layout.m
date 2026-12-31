/* Things iOS 6 draws for a screen 320 pt wide: the dock, the lock screen's slider, the pictures shown while an app starts, Camera's closed lens. Minimal declarations: no iOS SDK. */
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <string.h>
#include <sys/event.h>
#include <unistd.h>
extern Class objc_getClass(const char *), object_getClass(id); extern void *class_getInstanceMethod(Class, SEL), *method_setImplementation(void *, void *), *object_getInstanceVariable(id, const char *, void **); extern const char *getprogname(void);
typedef struct { float width, height; } CGSize; typedef struct { float x, y; } CGPoint; typedef struct { CGPoint origin; CGSize size; } CGRect;
typedef struct { float a, b, c, d, tx, ty; } Affine; extern void UIGraphicsBeginImageContextWithOptions(CGSize, signed char, float); extern id UIGraphicsGetImageFromCurrentImageContext(void); extern void UIGraphicsEndImageContext(void);
typedef struct { float m[16]; } Transform3D; extern Transform3D CATransform3DMakeScale(float, float, float); extern unsigned char CFPreferencesGetAppBooleanValue(id key, id app, unsigned char *exists);
@interface NSObject - (id)layer; - (void)setSublayerTransform:(Transform3D)t; - (CGRect)frame; - (id)view; - (id)precedingFixedSpace; - (float)width; - (void)setWidth:(float)w; - (signed char)isMinibar; - (id)contentView; - (signed char)isKindOfClass:(Class)c; - (id)subviews; - (unsigned)count; - (id)objectAtIndex:(unsigned)i; - (void)setFrame:(CGRect)r; - (CGRect)bounds; - (void)setBounds:(CGRect)r; - (void)setCenter:(CGPoint)p; - (void)setTransform:(Affine)t; - (CGSize)size; - (void)drawInRect:(CGRect)r; - (id)image; - (void)setImage:(id)i; - (id)bundleIdentifier; - (id)path; - (const char *)fileSystemRepresentation; - (const char *)UTF8String; - (id)stringByAppendingString:(id)s; - (void)_receivedMemoryNotification; - (id)specifierAtIndex:(int)i; - (int)indexForIndexPath:(id)p; - (id)name; - (signed char)isEqualToString:(id)s; - (id)objectForKey:(id)k; - (void)setProperty:(id)v forKey:(id)k; - (id)imageNamed:(id)n; - (id)imageNamed:(id)n inBundle:(id)b; - (id)_preferredImagePathByScaleInBundle:(id)b resourceName:(id)n ofType:(id)t scale:(float)s; @end
extern signed char class_addMethod(Class, SEL, void *, const char *); extern float doublesix_w, doublesix_h;
extern int doublesix_app_frame(id bundle, const char *exe, float *w, float *h);
#define W 375.0f
#define H 667.0f
static void *hook(const char *cls, SEL s, int meta, void *f) {     /* returns what was there, 0 if there is no such method */
    Class c = objc_getClass(cls); if (c && meta) c = object_getClass((id)c);
    void *m = c ? class_getInstanceMethod(c, s) : 0; return m ? method_setImplementation(m, f) : 0;
}
static id drawn(id src, CGSize canvas, CGRect r, int opaque) {
    UIGraphicsBeginImageContextWithOptions(canvas, opaque, 2.0f); [src drawInRect:r];
    id out = UIGraphicsGetImageFromCurrentImageContext(); UIGraphicsEndImageContext(); return out ? out : src;
}

/* ---- the dock's background, a theme's too: as wide as the screen */
static id (*real_dock)(id, SEL, int);
static id dock(id self, SEL cmd, int orientation) {
    id i = real_dock(self, cmd, orientation); CGSize s = { 0, 0 }; if (i) s = [i size];
    if (s.width <= 0 || s.width >= W) return i;
    CGSize c = { W, s.height }; CGRect r = { { 0, 0 }, c }; return drawn(i, c, r, 0);
}

/* ---- Newsstand: the title bar is a 320 pt picture; a shelf is a middle of 252 pt between two ends of 34, each with a shadow of the same size */
static id (*real_bar)(id, SEL, int); static void (*real_shelf)(id, SEL, int, int);
static id bar(id self, SEL cmd, int orientation) { id i = real_bar(self, cmd, orientation); CGSize c = { W, 0 }; if (i) c.height = [i size].height; if (c.height <= 0) return i; CGRect r = { { 0, 0 }, c }; return drawn(i, c, r, 1); }
static void shelf(id self, SEL cmd, int orientation, int index) {
    real_shelf(self, cmd, orientation, index); id l = [[self contentView] subviews];
    for (unsigned i = 0, n = [l count]; i < n; i++) { id v = [l objectAtIndex:i]; CGRect r = [v frame]; if (r.size.width == 252) r.size.width = W - 68; else if (r.origin.x == 286) r.origin.x = W - 34; else continue; [v setFrame:r]; }
}

/* ---- the status bar's words when there is no network. iOS 6's phone service cannot talk to this modem, so it says "Searching..." for ever;
   the modem loader asked the modem itself (cell/sahara.c do_sim) for a SIM card */
extern unsigned long long dispatch_time(unsigned long long, long long); extern const char _dispatch_main_q; extern void dispatch_after_f(unsigned long long, const void *queue, void *, void (*)(void *));
@interface NSObject (service) + (id)sharedDataManager; - (void)updateStatusBarItem:(int)i; - (id)_displayStringForSIMStatus:(id)s; @end
static id (*real_words)(id, SEL, int);
static int words_due;
static void words_again(void *x) { words_due = 0; [[(id)objc_getClass("SBStatusBarDataManager") sharedDataManager] updateStatusBarItem:4 /* service */]; }
static id words(id self, SEL cmd, int status) {
    if (status > 1 /* 0 and 1: searching */) return real_words(self, cmd, status);
    char c = 0; int fd = open("/private/var/run/doublesix_sim", O_RDONLY); if (fd >= 0) { if (read(fd, &c, 1) != 1) c = 0; close(fd); }
    if (!words_due) { words_due = 1; dispatch_after_f(dispatch_time(0, 15000000000LL), &_dispatch_main_q, 0, words_again); }     /* look again: the modem starts late, and a card may be put in */
    id none = c == '0' ? [self _displayStringForSIMStatus:@"kCTSIMSupportSIMStatusNotInserted"] : 0; return none ? none : real_words(self, cmd, 3 /* No Service */);
}

/* ---- slide to unlock: the groove grows by what the bar has over 320 pt, and the camera button keeps its distance to the right edge */
static float extra(id bar) { float w = [bar bounds].size.width - 320; return w > 0 ? w : 0; }
static float (*real_default)(id, SEL); static void (*real_well)(id, SEL, float); static void (*real_grabber)(id, SEL, signed char);
static float well_default(id self, SEL cmd) { return real_default(self, cmd) + extra(self); }
static void well(id self, SEL cmd, float w) { real_well(self, cmd, w + extra(self)); }
static void grabber(id self, SEL cmd, signed char on) {
    real_grabber(self, cmd, on); void *g = 0; object_getInstanceVariable(self, "_cameraGrabber", &g); if (!g) return;
    CGRect r = [(id)g frame]; r.origin.x = 271 + extra(self); [(id)g setFrame:r];
}

/* ---- the lock screen while music plays: the album art and its reflection are as wide as the screen instead of 320 pt */
#define ART "/System/Library/SpringBoardPlugins/NowPlayingArtLockScreen.lockbundle/NowPlayingArtLockScreen"
static void (*real_art)(id, SEL, int);
static void art(id self, SEL cmd, int orientation) {
    real_art(self, cmd, orientation); void *picture = 0, *reflection = 0; object_getInstanceVariable(self, "_imageView", &picture); object_getInstanceVariable(self, "_reflection", &reflection);
    CGRect r = [(id)picture frame], m = [(id)reflection frame]; r.origin.x = m.origin.x = 0; r.size.width = r.size.height = m.size.width = W; m.origin.y = r.origin.y + W;
    [(id)picture setFrame:r]; [(id)reflection setFrame:m];
}

/* ---- Notification Center's weather, which the tweak Forecast shows on the lock screen: Apple makes the box 320 pt wide and each city in it 316, on pages as wide as the screen */
#define WEATHER "/System/Library/WeeAppPlugins/WeatherNotifications.bundle/WeatherNotifications"
static id (*real_weather)(id, SEL), (*real_city)(id, SEL, id, int);
static id weather(id self, SEL cmd) { id s = real_weather(self, cmd), v = [s view]; CGRect r; if (v) { r = [v frame]; r.size.width = W; [v setFrame:r]; } return s; }
static id city(id self, SEL cmd, id pages, int index) {
    id c = real_city(self, cmd, pages, index), page = [c view], l = [page subviews]; if (!page) return c; float w = [page bounds].size.width - 4;
    for (unsigned i = 0, n = [l count]; i < n; i++) { id v = [l objectAtIndex:i]; CGRect r = [v frame]; if (r.origin.x == 2) { r.size.width = w; [v setFrame:r]; } }
    return c;
}

/* ---- Settings > DoubleSix > Larger Icons: home screen icons of 63 pt instead of 57 with 25 pt between them, as on newer iOS. Scales what is inside the icon (badge, name and shadow too):
 * Cylinder resets the transform of the icon and of the page itself. */
#define SWITCHER 2      /* the app switcher keeps its size, and so do magazines: they stand on Newsstand's shelf */
static void (*real_location)(id, SEL, int); static float (*real_side)(id, SEL), (*real_top)(id, SEL), (*real_bottom)(id, SEL), (*real_dock_top)(id, SEL);
static void location(id self, SEL cmd, int l) { real_location(self, cmd, l); float k = l == SWITCHER || [self isKindOfClass:objc_getClass("SBNewsstandItemIconViewBase")] ? 1 : 63 / 57.0f; [[self layer] setSublayerTransform:CATransform3DMakeScale(k, k, 1)]; }
static float side(id self, SEL cmd) { return real_side(self, cmd) + 10.5f; }
static float top(id self, SEL cmd) { return real_top(self, cmd) + 8; }
static float bottom(id self, SEL cmd) { return real_bottom(self, cmd) + 23; }
static float dock_top(id self, SEL cmd) { return real_dock_top(self, cmd) - 2; }      /* or the names touch the edge of the screen */

/* ---- the picture shown while an app starts. SpringBoard takes an app without 667 pt art for an iPhone 4 app and shows 320x480 of it. The app itself still has to be told
 * (activationSettings): a 568 pt app relies on it. The picture is laid out as DoubleSix.c will lay out the app. */
static signed char (*real_classic)(id, SEL); static id (*real_settings)(id, SEL), (*real_info)(id, SEL, int, float); static int telling;
static signed char classic(id self, SEL cmd) { return telling ? real_classic(self, cmd) : 0; }
static id settings(id self, SEL cmd) { telling++; id r = real_settings(self, cmd); telling--; return r; }
static id info(id self, SEL cmd, int orientation, float scale) {
    id n = real_info(self, cmd, orientation, scale), i = [n image]; CGSize s = { 0, 0 }; if (i) s = [i size];
    if (s.width <= 0 || s.height <= 0) return n;
    int land = s.width > s.height, bar = s.height == 548 || s.height == 460; CGSize c = { land ? H : W, land ? W : H };   /* bar: Apple's pictures leave out the status bar; so must ours */
    if (s.width == c.width && (s.height == c.height || s.height == c.height - 20)) return n;
    float w, h; doublesix_app_frame([self bundleIdentifier], [[self path] fileSystemRepresentation], &w, &h);
    if (land) { float t = w; w = h; h = t; }
    CGRect r = { { (c.width - w) / 2, (c.height - h) / 2 }, { w, h } };
    if (bar) { float t = h * 20 / (s.height + 20); r.origin.y += t - 20; r.size.height -= t; c.height -= 20; }
    [n setImage:drawn(i, c, r, 1)]; return n;
}

/* iOS 6 looks for -667h art here, then for the plain, iPhone 4 one: Apple's own apps have neither. Take the iPhone 5 picture before the plain one. */
static id (*real_path)(id, SEL, id, id, id, float);
static id path(id self, SEL cmd, id bundle, id base, id type, float scale) {
    id p = real_path(self, cmd, bundle, base, type, scale); if (p && strstr([p UTF8String], "-667h")) return p;
    id tall = [self _preferredImagePathByScaleInBundle:bundle resourceName:[base stringByAppendingString:@"-568h"] ofType:type scale:scale]; return tall ? tall : p;
}

/* ---- Camera: the closed lens is a 320x568 picture, and its centre is 24 pt above the middle of a 568 pt screen */
static void (*real_iris)(id, SEL); static CGPoint (*real_centre)(id, SEL);
static void iris(id self, SEL cmd) {
    real_iris(self, cmd); void *v = 0; object_getInstanceVariable(self, "_staticIrisView", &v); if (v) [(id)v setFrame:[self bounds]];
}
static CGPoint centre(id self, SEL cmd) { CGPoint p = real_centre(self, cmd); float h = [self bounds].size.height; if (h > 568) p.y *= h / 568; return p; }

/* ---- pictures made per screen height: UIKit looks for "name-667h", then for the plain one. iOS 6 has none of the first and often only "name-568h" (Phone's keypad, Clock's stripes): try that in between. */
static id (*real_named)(id, SEL, id), (*real_named_in)(id, SEL, id, id);
static id named(id self, SEL cmd, id n) {
    if (doublesix_h < 568) return real_named(self, cmd, n);     /* an iPhone 4 app */
    id i = [self imageNamed:[n stringByAppendingString:@"-667h"]]; if (!i) i = [self imageNamed:[n stringByAppendingString:@"-568h"]]; return i ? i : real_named(self, cmd, n);
}
static id named_in(id self, SEL cmd, id n, id b) {
    if (doublesix_h < 568) return real_named_in(self, cmd, n, b);
    id i = [self imageNamed:[n stringByAppendingString:@"-667h"] inBundle:b]; if (!i) i = [self imageNamed:[n stringByAppendingString:@"-568h"] inBundle:b]; return i ? i : real_named_in(self, cmd, n, b);
}

/* ---- Music's playing screen: iOS 6 puts the buttons, the lines between them and AirPlay where they go on 320 pt; only the volume slider's length follows the width, so it ran under AirPlay. Spread them all. */
static void (*real_transport)(id, SEL);
static void transport(id self, SEL cmd) {
    real_transport(self, cmd); float w = [self bounds].size.width, k = w / 320; if (w <= 320) return;
    void *back = 0, *slider = 0; object_getInstanceVariable(self, "_backgroundView", &back); object_getInstanceVariable(self, "_volumeSlider", &slider);
    id in[] = { self, (id)back };
    for (int j = 0; j < 2; j++) { id l = [in[j] subviews]; for (unsigned i = 0, n = [l count]; i < n; i++) {
        id v = [l objectAtIndex:i]; CGRect r = [v frame]; if (v == (id)back || (j && r.size.width > 2 && r.size.width != 320)) continue;
        if (v == (id)slider) { r.origin.x *= k; r.size.width = (r.size.width - (w - 320)) * k; }
        else if (r.size.width == 320) { r.origin.x = 0; r.size.width = w; }     /* the two halves of the shine */
        else r.origin.x = (r.origin.x + r.size.width / 2) * k - r.size.width / 2;
        r.origin.x = (int)(r.origin.x * 2 + .5f) / 2.0f; r.size.width = (int)(r.size.width * 2 + .5f) / 2.0f; [v setFrame:r];     /* whole pixels */
    } }
}

/* ---- Safari's bottom bar: fixed gaps before its icons, made for 320 pt. Landscape also has a full screen icon, and gaps for 568 pt on an iPhone 5, for 480 on anything else. Share out the rest, half a gap at either end */
static void (*real_spacing)(id, SEL);
static void spacing(id self, SEL cmd) {
    real_spacing(self, cmd); static const char *const item[] = { "_backItem", "_forwardItem", "_actionItem", "_bookmarksItem", "_tabExposeItem", "_fullscreenItem" };
    int land = [self isMinibar], n = land ? 6 : 5; float w = [self bounds].size.width, gap = (w - (land ? 480 : 320)) / n; if (gap <= 0 || w == 568) return;
    for (int i = 0; i < n; i++) { void *b = 0; object_getInstanceVariable(self, item[i], &b); id s = [(id)b precedingFixedSpace]; [s setWidth:[s width] + (i ? gap : gap / 2)]; }
}

/* ---- Phone's keypad and Clock's timer are made of pictures for the iPhone 5's 320x499 between the bars: let them lay themselves out for that and zoom the result (17 % wider, 20 % taller) */
static id (*real_make)(id, SEL, CGRect), (*real_make_for)(id, SEL, id);
static void fit(id self, SEL cmd, CGRect r) {
    CGRect b = { { 0, 0 }, { 320, 499 } }; if (r.size.width < 320 || r.size.height < 499) b.size = r.size; CGPoint c = { r.origin.x + r.size.width / 2, r.origin.y + r.size.height / 2 };
    Affine t = { b.size.width > 0 ? r.size.width / b.size.width : 1, 0, 0, b.size.height > 0 ? r.size.height / b.size.height : 1, 0, 0 }; [self setBounds:b]; [self setCenter:c]; [self setTransform:t];
}
static id make_for(id self, SEL cmd, id target) { doublesix_w = 320; doublesix_h = 568; id v = real_make_for(self, cmd, target); doublesix_w = W; doublesix_h = H; return v; }
static id make(id self, SEL cmd, CGRect r) { CGRect s = { { 0, 0 }, { 320, 499 } }; doublesix_w = 320; doublesix_h = 568; id v = real_make(self, cmd, s); doublesix_w = W; doublesix_h = H; fit(v, cmd, r); return v; }

/* ---- iCloud documents: Skeuse switches the service off (com.apple.ubd), and whoever asks for it waits until iOS kills the app ("failed to launch in time": Red Ball 4).
 * Answer what iOS answers when nobody is signed in: no iCloud. Steps aside when the service is there. */
static id no_token(id self, SEL cmd) { return 0; }
static id no_container(id self, SEL cmd, id name) { return 0; }

/* ---- low-memory warnings. UIKit waits for the kernel event iOS 6 had (EVFILT_VM); iOS 10's kernel refuses that one and has EVFILT_MEMORYSTATUS instead. Listen to it and call what UIKit would have. */
#define MEMORYSTATUS (-14)
#define WARN_OR_CRITICAL 6
extern void *dispatch_source_create(const void *type, unsigned long handle, unsigned long mask, void *queue); extern const char _dispatch_source_type_read, _dispatch_main_q;
extern void dispatch_source_set_event_handler_f(void *, void (*)(void *)), dispatch_set_context(void *, void *), dispatch_resume(void *);
static void (*real_receives)(id, SEL, signed char); static int memory_kq = -1; static signed char wants_warnings;
static void memory_low(void *app) {
    struct kevent e; struct timespec now = { 0, 0 }; int n = 0; while (kevent(memory_kq, 0, 0, &e, 1, &now) == 1) n++;
    if (n && wants_warnings) [(id)app _receivedMemoryNotification];
}
static void receives(id self, SEL cmd, signed char on) {
    real_receives(self, cmd, on); wants_warnings = on; if (!on || memory_kq >= 0) return;
    struct kevent e; EV_SET(&e, 0, MEMORYSTATUS, EV_ADD | EV_CLEAR, WARN_OR_CRITICAL, 0, 0);
    int q = kqueue(); if (q < 0) return;
    void *s = kevent(q, &e, 1, 0, 0, 0) ? 0 : dispatch_source_create(&_dispatch_source_type_read, q, 0, (void *)&_dispatch_main_q); if (!s) { close(q); return; }
    memory_kq = q; dispatch_set_context(s, self); dispatch_source_set_event_handler_f(s, memory_low); dispatch_resume(s);
}

/* ---- Settings gives its own icons (iconCache) only to its own rows, not to the ones PreferenceLoader adds */
static id (*real_cell)(id, SEL, id, id);
static id cell(id self, SEL cmd, id table, id at) {
    id s = [self specifierAtIndex:[self indexForIndexPath:at]]; void *icons = 0;
    if ([[s name] isEqualToString:@"DoubleSix"]) object_getInstanceVariable(self, "_iconCache", &icons);
    id i = [(id)icons objectForKey:@"Wallpaper"]; if (i) [s setProperty:i forKey:@"iconImage"];
    return real_cell(self, cmd, table, at);
}

/* ---- the Tweet sheet: a card 319 pt wide and a 320 x 568 pt picture that darkens the app behind it. The card lays out its contents from its own width.
   Apps load the sheet's code at first use: look for it whenever a view controller is made, the sheet itself is one */
static CGRect (*real_card)(id, SEL, int, unsigned, CGRect, CGRect); static void (*real_vignette)(id, SEL, int); static id (*real_nib)(id, SEL, id, id);
static CGRect card(id self, SEL cmd, int orientation, unsigned options, CGRect parent, CGRect keyboard) {
    CGRect r = real_card(self, cmd, orientation, options, parent, keyboard); if ((orientation == 1 || orientation == 2) && parent.size.width > 320) r.size.width += parent.size.width - 320; return r;
}
static void vignette(id self, SEL cmd, int orientation) {
    real_vignette(self, cmd, orientation); void *v = 0; object_getInstanceVariable(self, "_vignetteView", &v); if (!v) return;
    CGRect b = [(id)v bounds]; int wide = b.size.width > b.size.height; b.size.width = wide ? doublesix_h : doublesix_w; b.size.height = wide ? doublesix_w : doublesix_h; [(id)v setBounds:b];     /* turned by its transform; the centre is right */
}
static id nib(id self, SEL cmd, id name, id bundle) {
    if (!real_card && (real_card = hook("SLTwitterSheetCardView", @selector(cardRectForOrientation:options:parentBounds:keyboardFrame:), 1, (void *)card))) real_vignette = hook("SLTwitterComposeViewController", @selector(updateVignetteToOrientation:), 0, (void *)vignette);
    return real_nib(self, cmd, name, bundle);
}

__attribute__((constructor)) static void init(void) {
    const char *n = getprogname(); if (!n) return;
    real_named = hook("UIImage", @selector(_deviceSpecificImageNamed:), 1, (void *)named); real_named_in = hook("UIImage", @selector(_deviceSpecificImageNamed:inBundle:), 1, (void *)named_in);
    real_receives = hook("UIApplication", @selector(setReceivesMemoryWarnings:), 0, (void *)receives);
    if (access("/System/Library/LaunchDaemons/com.apple.ubd.plist", F_OK) && errno == ENOENT) {
        hook("NSFileManager", @selector(ubiquityIdentityToken), 0, (void *)no_token); hook("NSFileManager", @selector(URLForUbiquityContainerIdentifier:), 0, (void *)no_container);
    }
    if (!strcmp(n, "Preferences")) real_cell = hook("PrefsListController", @selector(tableView:cellForRowAtIndexPath:), 0, (void *)cell);
    if (!strcmp(n, "MobileSafari")) real_spacing = hook("BrowserToolbar", @selector(_updateFixedSpacing), 0, (void *)spacing);
    /* shortcut: only Camera itself, add the apps that load PhotoLibrary later when their built-in camera should match */
    if (!strcmp(n, "Camera")) {
        real_iris = hook("PLCameraView", @selector(showStaticClosedIris), 0, (void *)iris); real_centre = hook("PLCameraView", @selector(_irisCenter), 0, (void *)centre);
    }
    int phone = !strcmp(n, "MobilePhone"); const char *view = phone ? "DialerView" : "TimerPhoneControlsView";
    if ((phone || !strcmp(n, "MobileTimer")) && doublesix_w == W && objc_getClass(view)) {
        if (phone) real_make = hook(view, @selector(initWithFrame:), 0, (void *)make); else real_make_for = hook(view, @selector(initWithTarget:), 0, (void *)make_for);
        class_addMethod(objc_getClass(view), @selector(setFrame:), (void *)fit, "v24@0:4{CGRect={CGPoint=ff}{CGSize=ff}}8");
    }
    if (doublesix_w > 320) real_nib = hook("UIViewController", @selector(initWithNibName:bundle:), 0, (void *)nib);
    real_transport = hook("IUPortraitTransportControls", @selector(_layoutSubviews), 0, (void *)transport);
    if (strcmp(n, "SpringBoard")) return;
    real_dock = hook("SBDockIconListView", @selector(backgroundImageForOrientation:), 1, (void *)dock);
    unsigned char set = 0, on = CFPreferencesGetAppBooleanValue(@"large-icons", @"com.doublesix.appsize", &set);
    if (on || !set) {
        real_location = hook("SBIconView", @selector(setLocation:), 0, (void *)location); real_side = hook("SBIconListView", @selector(sideIconInset), 0, (void *)side);
        real_top = hook("SBIconListView", @selector(topIconInset), 0, (void *)top); real_bottom = hook("SBIconListView", @selector(bottomIconInset), 0, (void *)bottom);
        real_dock_top = hook("SBDockIconListView", @selector(topIconInset), 0, (void *)dock_top);
    }
    real_words = hook("SBStatusBarDataManager", @selector(_displayStringForRegistrationStatus:), 0, (void *)words);
    real_bar = hook("SBNewsstandFolderView", @selector(_navbarImageForOrientation:), 1, (void *)bar); real_shelf = hook("SBNewsstandShelfView", @selector(configureForOrientation:shelfIndex:), 0, (void *)shelf);
    real_default = hook("TPBottomLockBar", @selector(defaultWellWidth), 0, (void *)well_default); real_well = hook("TPBottomLockBar", @selector(setKnobWellWidth:), 0, (void *)well);
    real_grabber = hook("SBAwayLockBar", @selector(setShowsCameraGrabber:), 0, (void *)grabber);
    dlopen(WEATHER, RTLD_LAZY); real_weather = hook("WeatherWeeAppController", @selector(init), 0, (void *)weather); real_city = hook("WeatherWeeAppController", @selector(pageController:viewControllerAtIndex:), 0, (void *)city);
    dlopen(ART, RTLD_LAZY); real_art = hook("NowPlayingArtPluginController", @selector(_layoutForInterfaceOrientation:), 0, (void *)art);     /* SpringBoard loads it at the first song */
    real_settings = hook("SBApplication", @selector(activationSettings), 0, (void *)settings); if (!real_settings) return;
    real_path = hook("SBApplication", @selector(_preferredImagePathInBundle:baseResourceName:ofType:scale:), 0, (void *)path);
    real_info = hook("SBApplication", @selector(_newDefaultImageInfoForLaunchingOrientation:scale:), 0, (void *)info); if (real_info) real_classic = hook("SBApplication", @selector(isClassic), 0, (void *)classic);
}
