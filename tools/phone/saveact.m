// Saves this phone's own genuine activation from a running, jailbroken iOS 12. Reads only. Writes one plist to stdout.
// SPDX-License-Identifier: GPL-2.0-or-later
#import <Foundation/Foundation.h>
#import <Security/Security.h>
#include <sys/stat.h>

static id plain(id v) {
    if ([v isKindOfClass:NSString.class] || [v isKindOfClass:NSData.class] || [v isKindOfClass:NSNumber.class] || [v isKindOfClass:NSDate.class]) return v;
    return nil;
}

int main(int argc, char **argv) { @autoreleasepool {
    NSString *root = argc > 1 ? @(argv[1]) : @"";
    NSMutableDictionary *files = [NSMutableDictionary dictionary];
    NSMutableArray *keys = [NSMutableArray array], *problems = [NSMutableArray array];
    // folder : text a path in it must contain (empty = everything)
    NSArray *want = @[@[@"/private/var/containers/Data/System", @"activation_record"], @[@"/private/var/containers/Data/System", @"data_ark"],
        @[@"/private/var/containers/Data/System", @"FairPlay"], @[@"/private/var/containers/Data/System", @"IC-Info"],
        @[@"/private/var/mobile/Library/mad", @""], @[@"/private/var/mobile/Library/FairPlay", @""], @[@"/private/var/mobile/Media/iTunes_Control/iTunes", @"IC-Info"],
        @[@"/private/var/root/Library/Lockdown", @""], @[@"/private/var/wireless/Library/Preferences", @"commcenter"],
        @[@"/private/var/wireless/baseband_data", @""], @[@"/private/var/hardware", @""]];
    for (NSArray *w in want) {
        NSString *dir = [root stringByAppendingString:w[0]];
        for (NSString *sub in [NSFileManager.defaultManager enumeratorAtPath:dir]) {
            if ([w[1] length] && [sub rangeOfString:w[1] options:NSCaseInsensitiveSearch].location == NSNotFound) continue;
            NSString *p = [dir stringByAppendingPathComponent:sub]; struct stat st;
            if (lstat(p.fileSystemRepresentation, &st) || !S_ISREG(st.st_mode)) continue;
            NSError *e = nil; NSData *d = st.st_size > 32 << 20 ? nil : [NSData dataWithContentsOfFile:p options:0 error:&e];
            NSString *name = [p substringFromIndex:root.length];
            if (d) files[name] = @{@"data": d, @"uid": @(st.st_uid), @"gid": @(st.st_gid), @"mode": @(st.st_mode & 07777)};
            else [problems addObject:[NSString stringWithFormat:@"%@: %@", name, e ? e.localizedDescription : @"too big"]];
        }
    }
#ifndef NO_KEYCHAIN
    for (id cls in @[(id)kSecClassKey, (id)kSecClassCertificate, (id)kSecClassGenericPassword]) {
        CFTypeRef out = NULL;
        OSStatus r = SecItemCopyMatching((CFDictionaryRef)@{(id)kSecClass: cls, (id)kSecAttrAccessGroup: @"lockdown-identities",
            (id)kSecMatchLimit: (id)kSecMatchLimitAll, (id)kSecReturnData: @YES, (id)kSecReturnAttributes: @YES}, &out);
        if (r) { [problems addObject:[NSString stringWithFormat:@"keychain %@: %d", cls, (int)r]]; continue; }
        for (NSDictionary *it in (__bridge_transfer NSArray *)out) {
            NSMutableDictionary *o = [NSMutableDictionary dictionaryWithObject:cls forKey:@"class"];
            for (id k in it) if (plain(it[k])) o[[k description]] = it[k];
            [keys addObject:o];
        }
    }
#endif
    NSData *x = [NSPropertyListSerialization dataWithPropertyList:@{@"files": files, @"keychain": keys, @"problems": problems}
        format:NSPropertyListBinaryFormat_v1_0 options:0 error:NULL];
    return x && fwrite(x.bytes, 1, x.length, stdout) == x.length && !fflush(stdout) ? 0 : 1;
} }
