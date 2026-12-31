/* The size of each app. SpringBoard asks the first time a non-Apple app is opened; Settings > DoubleSix (settings.m) lists them all.
 * Stored as "size-<bundle id>" in com.doublesix.appsize; DoubleSix.c applies it when the app starts. Minimal declarations: no iOS SDK. */
#include <string.h>
extern Class objc_getClass(const char *); extern void *class_getInstanceMethod(Class, SEL), *method_setImplementation(void *, void *); extern const char *getprogname(void);
extern int doublesix_app_size(id bundle); extern void CFPreferencesSetAppValue(id key, id value, id app); extern unsigned char CFPreferencesAppSynchronize(id app);
#define PREFS @"com.doublesix.appsize"
#define CLS(n) ((Class)objc_getClass(n))
@interface NSObject + (id)alloc; - (id)retain; - (void)release; - (id)autorelease; - (signed char)isKindOfClass:(Class)c; @end
@interface NSString : NSObject + (id)stringWithFormat:(id)f, ...; - (signed char)hasPrefix:(id)s; - (signed char)hasSuffix:(id)s; - (signed char)isEqualToString:(id)s; - (id)stringByAppendingPathComponent:(id)s; - (id)stringByAppendingString:(id)s; - (unsigned)length; - (id)substringToIndex:(unsigned)i; - (int)caseInsensitiveCompare:(id)s; @end
@interface NSNumber : NSObject + (id)numberWithInt:(int)n; @end
@interface UIAlertView : NSObject - (id)initWithTitle:(id)t message:(id)m delegate:(id)d cancelButtonTitle:(id)c otherButtonTitles:(id)o, ...; - (void)show; @end
@interface SBApplication : NSObject - (id)bundleIdentifier; - (id)displayName; - (signed char)isRunning; @end
@interface DoubleSixSizeAlert : NSObject + (void)alertView:(id)a didDismissWithButtonIndex:(int)i; @end

static int asks(id bundle) { return [bundle isKindOfClass:CLS("NSString")] && ![bundle hasPrefix:@"com.apple."]; }
/* ---- SpringBoard: ask, then open the app */
static void (*real_activate)(id, SEL, id); static id waiting, controller; static SEL activate_sel;
static void activate(id self, SEL cmd, id app) {
    id b = [app bundleIdentifier];
    if (!app || !asks(b) || [app isRunning] || doublesix_app_size(b)) { real_activate(self, cmd, app); return; }
    if (waiting) return;                                      /* the question is already on screen */
    waiting = [app retain]; controller = self; activate_sel = cmd;
    id a = [[UIAlertView alloc] initWithTitle:[NSString stringWithFormat:@"Choose a Size for “%@”", [app displayName]] message:@"You can change this later in Settings > DoubleSix." delegate:(id)objc_getClass("DoubleSixSizeAlert")
        cancelButtonTitle:@"Cancel" otherButtonTitles:@"iPhone 5 Size", @"iPhone 5 Size, Enlarged", @"iPhone 6 Size", (id)0];
    [a show]; [a release];
}
@implementation DoubleSixSizeAlert
+ (void)alertView:(id)a didDismissWithButtonIndex:(int)i {    /* 0 = Cancel (ask again next time); 1..3 = the three sizes, in order */
    id app = waiting; waiting = 0;
    if (i >= 1 && i <= 3) {
        CFPreferencesAppSynchronize(PREFS);
        CFPreferencesSetAppValue([NSString stringWithFormat:@"size-%@", [app bundleIdentifier]], [NSNumber numberWithInt:i], PREFS); CFPreferencesAppSynchronize(PREFS);
        real_activate(controller, activate_sel, app);
    }
    [app release];
}
@end

/* This device has no APNs push identity (never activated), so when an app registers for remote
 * notifications SpringBoard pops SBRemoteNotificationNeedIdentityAlert ("Connect to iTunes to Use
 * Push Notifications"). Drop just that alert at the controller; everything else still shows. */
static int is_pushnag(id item) { return [item isKindOfClass:CLS("SBRemoteNotificationNeedIdentityAlert")]; }
static void (*real_alert)(id, SEL, id);
static void drop_alert(id self, SEL cmd, id item) { if (is_pushnag(item)) return; real_alert(self, cmd, item); }

/* ---- A welcome, once: until OK is pressed. SpringBoard keeps an alert that must not show on the lock screen (or during iOS's Setup) until the phone is unlocked. */
extern unsigned char CFPreferencesGetAppBooleanValue(id key, id app, unsigned char *exists); extern Class objc_allocateClassPair(Class, const char *, unsigned long); extern void objc_registerClassPair(Class); extern signed char class_addMethod(Class, SEL, void *, const char *);
extern unsigned long long dispatch_time(unsigned long long, long long); extern const char _dispatch_main_q; extern void dispatch_after_f(unsigned long long, const void *queue, void *, void (*)(void *));
@interface NSObject (welcome) + (id)sharedInstance; - (id)init; - (void)activateAlertItem:(id)a; - (id)alertSheet; - (void)setTitle:(id)t; - (void)setMessage:(id)m; - (int)addButtonWithTitle:(id)t; - (void)dismiss; - (void)setPendInSetupIfNotAllowed:(signed char)p; @end
static void welcome_text(id self, SEL cmd, signed char locked, signed char passcode) {
    id a = [self alertSheet]; [a setTitle:@"Welcome to DoubleSix!"]; [a setMessage:@"You'll find DoubleSix's options in Settings. Please also install certificates from tlsroot.litten.ca."]; [a addButtonWithTitle:@"OK"];
}
static void welcome_ok(id self, SEL cmd, id alert, int button) { CFPreferencesSetAppValue(@"welcomed", [NSNumber numberWithInt:1], PREFS); CFPreferencesAppSynchronize(PREFS); [self dismiss]; }
static signed char no(id self, SEL cmd) { return 0; }
static signed char yes(id self, SEL cmd) { return 1; }
static void welcome(void *unused) {
    Class item = objc_getClass("SBAlertItem"), c = item ? objc_allocateClassPair(item, "DoubleSixWelcome", 0) : 0; if (!c) return;     /* made here: only SpringBoard has SBAlertItem */
    class_addMethod(c, @selector(configure:requirePasscodeForActions:), (void *)welcome_text, "v16@0:4c8c12"); class_addMethod(c, @selector(alertView:clickedButtonAtIndex:), (void *)welcome_ok, "v16@0:4@8i12");
    class_addMethod(c, @selector(shouldShowInLockScreen), (void *)no, "c8@0:4"); class_addMethod(c, @selector(reappearsAfterLock), (void *)yes, "c8@0:4"); class_addMethod(c, @selector(reappearsAfterUnlock), (void *)yes, "c8@0:4"); objc_registerClassPair(c);
    id a = [[c alloc] init]; [a setPendInSetupIfNotAllowed:1]; [[CLS("SBAlertItemsController") sharedInstance] activateAlertItem:a]; [a release];
}

__attribute__((constructor)) static void init(void) {
    const char *n = getprogname(); if (!n || strcmp(n, "SpringBoard")) return;
    Class c = objc_getClass("SBUIController"); void *m = c ? class_getInstanceMethod(c, @selector(activateApplicationAnimated:)) : 0; if (m) real_activate = (void (*)(id, SEL, id))method_setImplementation(m, (void *)activate);
    c = objc_getClass("SBAlertItemsController"); m = c ? class_getInstanceMethod(c, @selector(activateAlertItem:)) : 0;     /* every alert goes through here */
    if (m) real_alert = (void (*)(id, SEL, id))method_setImplementation(m, (void *)drop_alert);
    if (!CFPreferencesGetAppBooleanValue(@"welcomed", PREFS, 0)) dispatch_after_f(dispatch_time(0, 5000000000LL), &_dispatch_main_q, 0, welcome);      /* once SpringBoard is up */
}
