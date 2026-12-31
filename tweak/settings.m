/* Settings > DoubleSix: the size of every app. PreferenceLoader loads this bundle; sizes.m asks for the size of a new app, DoubleSix.c applies it. Minimal declarations: no iOS SDK. */
#include <spawn.h>
extern Class objc_getClass(const char *); extern unsigned char CFPreferencesAppSynchronize(id app);
#define PREFS @"com.doublesix.appsize"
#define CLS(n) ((Class)objc_getClass(n))
@interface NSObject { Class isa; } - (id)retain; - (id)autorelease; - (signed char)isKindOfClass:(Class)c; @end
@interface NSString : NSObject + (id)stringWithFormat:(id)f, ...; - (signed char)hasPrefix:(id)s; - (signed char)hasSuffix:(id)s; - (signed char)isEqualToString:(id)s; - (id)stringByAppendingPathComponent:(id)s; - (id)stringByAppendingString:(id)s; - (unsigned)length; - (id)stringByDeletingPathExtension; - (id)substringToIndex:(unsigned)i; - (int)caseInsensitiveCompare:(id)s; @end
@interface NSNumber : NSObject + (id)numberWithInt:(int)n; @end
@interface NSArray : NSObject + (id)arrayWithObjects:(id)o, ...; - (unsigned)count; - (id)objectAtIndex:(unsigned)i; - (signed char)containsObject:(id)o; - (id)sortedArrayUsingSelector:(SEL)s; @end
@interface NSMutableArray : NSArray + (id)array; - (void)addObject:(id)o; - (void)addObjectsFromArray:(id)a; @end
@interface NSDictionary : NSObject + (id)dictionaryWithContentsOfFile:(id)p; - (id)objectForKey:(id)k; - (id)allKeys; @end
@interface NSMutableDictionary : NSDictionary + (id)dictionary; - (void)setObject:(id)o forKey:(id)k; @end
@interface NSBundle : NSObject + (id)bundleWithPath:(id)p; - (id)localizedInfoDictionary; @end
@interface NSFileManager : NSObject + (id)defaultManager; - (id)contentsOfDirectoryAtPath:(id)p error:(id *)e; - (signed char)fileExistsAtPath:(id)p; @end
typedef struct { float width, height; } CGSize; typedef struct { float x, y; } CGPoint; typedef struct { CGPoint origin; CGSize size; } CGRect;
extern void UIGraphicsBeginImageContextWithOptions(CGSize, signed char, float); extern id UIGraphicsGetImageFromCurrentImageContext(void); extern void UIGraphicsEndImageContext(void);
@interface UIImage : NSObject + (id)imageWithContentsOfFile:(id)p; - (void)drawInRect:(CGRect)r; @end
@interface UIBezierPath : NSObject + (id)bezierPathWithRoundedRect:(CGRect)r cornerRadius:(float)c; - (void)addClip; @end
#define ICON 40.0f   /* fill the 44 pt row; iOS icon corner ratio ~0.22 */
/* Settings shows icons as stored (small ones look tiny, square ones look square). Redraw each at cell height with rounded corners. */
static id rounded_icon(id src) {
    if (!src) return 0;
    CGSize sz = { ICON, ICON }; CGRect r = { { 0, 0 }, { ICON, ICON } };
    UIGraphicsBeginImageContextWithOptions(sz, 0, 2.0f);
    [[(id)objc_getClass("UIBezierPath") bezierPathWithRoundedRect:r cornerRadius:ICON * 0.22f] addClip];
    [src drawInRect:r];
    id out = UIGraphicsGetImageFromCurrentImageContext(); UIGraphicsEndImageContext();
    return out ? out : src;
}
@interface PSSpecifier : NSObject + (id)groupSpecifierWithName:(id)n; + (id)preferenceSpecifierNamed:(id)n target:(id)t set:(SEL)s get:(SEL)g detail:(Class)d cell:(int)c edit:(Class)e; - (void)setButtonAction:(SEL)a; - (void)setProperty:(id)p forKey:(id)k; - (void)setValues:(id)v titles:(id)t; @end
@interface PSListController : NSObject { id _specifiers; } @end
@interface PSSpecifier (read) - (id)name; - (id)propertyForKey:(id)k; @end
@interface UIColor : NSObject + (id)clearColor; + (id)grayColor; + (id)colorWithWhite:(float)w alpha:(float)a; - (void *)CGColor; @end
@interface UIFont : NSObject + (id)boldSystemFontOfSize:(float)s; + (id)systemFontOfSize:(float)s; @end
@interface CALayer : NSObject - (void)setBorderWidth:(float)w; - (void)setBorderColor:(void *)c; @end
@interface UIView : NSObject + (id)alloc; - (id)init; - (CGRect)bounds; - (void)setFrame:(CGRect)r; - (void)addSubview:(id)v; - (void)setBackgroundColor:(id)c; - (void)setContentMode:(int)m; - (id)layer; - (void)release; @end
@interface UIImageView : UIView - (void)setImage:(id)i; @end
@interface UILabel : UIView - (void)setText:(id)t; - (void)setFont:(id)f; - (void)setTextColor:(id)c; - (void)setNumberOfLines:(int)n; - (CGSize)sizeThatFits:(CGSize)s; @end
@interface PSTableCell : UIView - (id)initWithStyle:(int)s reuseIdentifier:(id)i specifier:(id)p; - (void)refreshCellContentsWithSpecifier:(id)p; - (void)layoutSubviews; - (id)contentView; - (id)textLabel; - (void)setSelectionStyle:(int)s; @end

static int enlarge_default(id b) {   /* these four default to Enlarged, but stay changeable */
    return [b isEqualToString:@"com.apple.calculator"] || [b isEqualToString:@"com.apple.mobilenotes"] || [b isEqualToString:@"com.apple.compass"] || [b isEqualToString:@"com.apple.weather"];
}

/* ---- Settings: the app's icon file, largest first (CFBundleIcons, then the old keys, then icon.png). "" if none. */
static id icon_path(id info, id appdir) {
    id cand = [NSMutableArray array], icons = [info objectForKey:@"CFBundleIcons"], files = 0, fm = [NSFileManager defaultManager];
    if ([icons isKindOfClass:CLS("NSDictionary")]) { id pri = [icons objectForKey:@"CFBundlePrimaryIcon"]; if ([pri isKindOfClass:CLS("NSDictionary")]) files = [pri objectForKey:@"CFBundleIconFiles"]; }
    if (![files isKindOfClass:CLS("NSArray")]) files = [info objectForKey:@"CFBundleIconFiles"];
    if ([files isKindOfClass:CLS("NSArray")]) for (int i = (int)[files count] - 1; i >= 0; i--) [cand addObject:[files objectAtIndex:i]];
    id one = [info objectForKey:@"CFBundleIconFile"]; if ([one isKindOfClass:CLS("NSString")]) [cand addObject:one];
    [cand addObject:@"icon"]; [cand addObject:@"Icon"];
    id suf[] = { @"@2x~iphone", @"@2x", @"~iphone", @"" };
    for (unsigned i = 0; i < [cand count]; i++) {
        id base = [cand objectAtIndex:i]; if (![base isKindOfClass:CLS("NSString")]) continue;
        if ([base hasSuffix:@".png"]) base = [base substringToIndex:[base length] - 4];
        for (int s = 0; s < 4; s++) {
            id path = [appdir stringByAppendingPathComponent:[[base stringByAppendingString:suf[s]] stringByAppendingString:@".png"]];
            if ([fm fileExistsAtPath:path]) return path;
        }
    }
    return @"";
}

/* system==1 collects Apple's apps, system==0 the rest; value = {name, bundle, icon path} */
static void add_apps(id names, id dir, int system) {
    id fm = [NSFileManager defaultManager], l = [fm contentsOfDirectoryAtPath:dir error:0];
    for (unsigned i = 0; i < [l count]; i++) if ([[l objectAtIndex:i] hasSuffix:@".app"]) {
        id apppath = [dir stringByAppendingPathComponent:[l objectAtIndex:i]];
        id d = [NSDictionary dictionaryWithContentsOfFile:[apppath stringByAppendingPathComponent:@"Info.plist"]], b = [d objectForKey:@"CFBundleIdentifier"], n = [d objectForKey:@"CFBundleDisplayName"], g = [d objectForKey:@"SBAppTags"];
        id t = [[NSBundle bundleWithPath:apppath] localizedInfoDictionary]; if ([[t objectForKey:@"CFBundleDisplayName"] isKindOfClass:CLS("NSString")]) n = [t objectForKey:@"CFBundleDisplayName"];
        if (![n isKindOfClass:CLS("NSString")] || [n isEqualToString:@""]) n = [d objectForKey:@"CFBundleName"];
        if (![n isKindOfClass:CLS("NSString")] || [n isEqualToString:@""]) n = [[l objectAtIndex:i] stringByDeletingPathExtension];
        if (![b isKindOfClass:CLS("NSString")]) continue;
        if (system != [b hasPrefix:@"com.apple."]) continue;
        if ([g isKindOfClass:CLS("NSArray")] && [g containsObject:@"hidden"]) continue;
        [names setObject:[NSArray arrayWithObjects:n, b, icon_path(d, apppath), (id)0] forKey:[NSString stringWithFormat:@"%@\n%@", n, b]];
    }
}

/* one row per app: a size picker, with the app's icon. defval = selected when nothing is set; ask = offer "Ask" (non-Apple apps only). */
static void add_rows(id out, id dict, id target, int defval, int ask) {
    id spec = (id)objc_getClass("PSSpecifier"), keys = [[dict allKeys] sortedArrayUsingSelector:@selector(caseInsensitiveCompare:)];
    id vals = ask ? [NSArray arrayWithObjects:[NSNumber numberWithInt:0], [NSNumber numberWithInt:1], [NSNumber numberWithInt:2], [NSNumber numberWithInt:3], (id)0]
                  : [NSArray arrayWithObjects:[NSNumber numberWithInt:1], [NSNumber numberWithInt:2], [NSNumber numberWithInt:3], (id)0];
    id titles = ask ? [NSArray arrayWithObjects:@"Ask", @"iPhone 5", @"Enlarged", @"iPhone 6", (id)0]
                    : [NSArray arrayWithObjects:@"iPhone 5", @"Enlarged", @"iPhone 6", (id)0];
    for (unsigned i = 0; i < [keys count]; i++) {
        id a = [dict objectForKey:[keys objectAtIndex:i]];
        id s = [spec preferenceSpecifierNamed:[a objectAtIndex:0] target:target set:@selector(setPreferenceValue:specifier:) get:@selector(readPreferenceValue:) detail:CLS("PSListItemsController") cell:2 /* PSLinkListCell */ edit:(Class)0];
        [s setProperty:PREFS forKey:@"defaults"]; [s setProperty:[NSString stringWithFormat:@"size-%@", [a objectAtIndex:1]] forKey:@"key"]; [s setProperty:[NSNumber numberWithInt:(enlarge_default([a objectAtIndex:1]) ? 2 : defval)] forKey:@"default"];
        [s setValues:vals titles:titles];
        id ip = [a objectAtIndex:2];
        if ([ip isKindOfClass:CLS("NSString")] && ![ip isEqualToString:@""]) { id img = rounded_icon([CLS("UIImage") imageWithContentsOfFile:ip]); if (img) [s setProperty:img forKey:@"iconImage"]; }
        [out addObject:s];
    }
}

static id group(id name, id footer) { id g = [(id)objc_getClass("PSSpecifier") groupSpecifierWithName:name]; if (footer) [g setProperty:footer forKey:@"footerText"]; return g; }

/* ---- Size descriptions: a screenshot on the left, the size's name and what it does on the right. Pictures: size-1.png ... size-3.png in this bundle; an empty frame until there is one */
#define SHOT_W 108.0f
#define SHOT_H 192.0f
#define GAP 12.0f
@interface DoubleSixSizeCell : PSTableCell { UIImageView *shot; UILabel *name, *text; } @end
@implementation DoubleSixSizeCell
- (id)initWithStyle:(int)s reuseIdentifier:(id)i specifier:(id)p {
    if (!(self = [super initWithStyle:s reuseIdentifier:i specifier:p])) return self;
    [self setSelectionStyle:0]; id clear = [CLS("UIColor") clearColor];
    shot = [[CLS("UIImageView") alloc] init]; [shot setContentMode:1 /* aspect fit */]; [shot setBackgroundColor:[CLS("UIColor") colorWithWhite:.88f alpha:1]]; [[shot layer] setBorderWidth:.5f]; [[shot layer] setBorderColor:[[CLS("UIColor") grayColor] CGColor]];
    name = [[CLS("UILabel") alloc] init]; [name setFont:[CLS("UIFont") boldSystemFontOfSize:17]]; [name setBackgroundColor:clear];
    text = [[CLS("UILabel") alloc] init]; [text setFont:[CLS("UIFont") systemFontOfSize:14]]; [text setTextColor:[CLS("UIColor") grayColor]]; [text setNumberOfLines:0]; [text setBackgroundColor:clear];
    id c = [self contentView]; [c addSubview:shot]; [c addSubview:name]; [c addSubview:text]; [shot release]; [name release]; [text release];
    return self;
}
- (void)refreshCellContentsWithSpecifier:(id)p {
    [super refreshCellContentsWithSpecifier:p]; [[self textLabel] setText:0];
    [shot setImage:[CLS("UIImage") imageWithContentsOfFile:[p propertyForKey:@"shot"]]]; [name setText:[p name]]; [text setText:[p propertyForKey:@"text"]];
}
- (void)layoutSubviews {
    [super layoutSubviews]; CGRect b = [[self contentView] bounds]; float x = GAP + SHOT_W + GAP, w = b.size.width - x - GAP;
    CGSize room = { w, SHOT_H }, t = [text sizeThatFits:room]; float y = (int)((b.size.height - 22 - 3 - t.height) / 2);
    CGRect s = { { GAP, (b.size.height - SHOT_H) / 2 }, { SHOT_W, SHOT_H } }, n = { { x, y }, { w, 22 } }, d = { { x, y + 25 }, { w, t.height } };
    [shot setFrame:s]; [name setFrame:n]; [text setFrame:d];
}
@end
@interface DoubleSixSizesController : PSListController @end
@implementation DoubleSixSizesController
- (id)specifiers {
    if (_specifiers) return _specifiers;
    id out = [NSMutableArray array], names[] = { @"iPhone 5", @"Enlarged", @"iPhone 6" }, texts[] = { @"Apps show at their original size.", @"Uses the iPhone 5's sizing but enlarged to fill the screen.", @"Forced to the iPhone 6's sizing. Will break some apps' UI." };
    for (int i = 0; i < 3; i++) {
        id s = [(id)objc_getClass("PSSpecifier") preferenceSpecifierNamed:names[i] target:self set:(SEL)0 get:(SEL)0 detail:(Class)0 cell:4 /* PSTitleValueCell */ edit:(Class)0];
        [s setProperty:(id)CLS("DoubleSixSizeCell") forKey:@"cellClass"]; [s setProperty:[NSNumber numberWithInt:(int)(SHOT_H + 2 * GAP)] forKey:@"height"]; [s setProperty:texts[i] forKey:@"text"];
        [s setProperty:[NSString stringWithFormat:@"/Library/PreferenceBundles/DoubleSix.bundle/size-%d.png", i + 1] forKey:@"shot"]; [out addObject:group(0, 0)]; [out addObject:s];
    }
    return _specifiers = [out retain];
}
@end

@interface DoubleSixController : PSListController @end
@implementation DoubleSixController
- (id)specifiers {
    if (_specifiers) return _specifiers;
    CFPreferencesAppSynchronize(PREFS);                      /* SpringBoard may have saved an answer since */
    id out = [NSMutableArray array], user = [NSMutableDictionary dictionary], system = [NSMutableDictionary dictionary], root = @"/var/mobile/Applications", l = [[NSFileManager defaultManager] contentsOfDirectoryAtPath:root error:0];
    for (unsigned i = 0; i < [l count]; i++) add_apps(user, [root stringByAppendingPathComponent:[l objectAtIndex:i]], 0);
    add_apps(system, @"/Applications", 1); add_apps(user, @"/Applications", 0);     /* Cydia installs its apps next to Apple's */
    [out addObject:group(0, @"Makes icons larger and slightly denser, like more modern iOS versions. Respring to apply. Disable if using a tweak like Iconoclasm.")];
    id large = [(id)objc_getClass("PSSpecifier") preferenceSpecifierNamed:@"Larger Icons" target:self set:@selector(setPreferenceValue:specifier:) get:@selector(readPreferenceValue:) detail:(Class)0 cell:6 /* PSSwitchCell */ edit:(Class)0];
    [large setProperty:PREFS forKey:@"defaults"]; [large setProperty:@"large-icons" forKey:@"key"]; [large setProperty:[NSNumber numberWithInt:1] forKey:@"default"]; [out addObject:large];
    id b = [(id)objc_getClass("PSSpecifier") preferenceSpecifierNamed:@"Respring" target:self set:(SEL)0 get:(SEL)0 detail:(Class)0 cell:13 /* PSButtonCell */ edit:(Class)0]; [b setButtonAction:@selector(respring)]; [out addObject:b];
    [out addObject:group(0, @"After changing an app's size, kill it and relaunch for changes to take effect.")];
    [out addObject:[(id)objc_getClass("PSSpecifier") preferenceSpecifierNamed:@"Size descriptions" target:self set:(SEL)0 get:(SEL)0 detail:CLS("DoubleSixSizesController") cell:1 /* PSLinkCell */ edit:(Class)0]];
    [out addObject:group(@"System Apps", 0)]; add_rows(out, system, self, 3 /* iPhone 6 */, 0);
    [out addObject:group(@"User Apps", 0)]; add_rows(out, user, self, 0 /* Ask */, 1);
    id end = group(0, @"Made with \u2764\ufe0f by calvinkNT"); [end setProperty:[NSNumber numberWithInt:1] forKey:@"footerAlignment"]; [out addObject:end];
    return _specifiers = [out retain];
}
- (void)respring { CFPreferencesAppSynchronize(PREFS); char *args[] = { "killall", "SpringBoard", 0 }; pid_t p; posix_spawn(&p, "/usr/bin/killall", 0, 0, args, 0); }
@end
