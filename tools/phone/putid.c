/* putid (armv7s, iOS 6): puts this phone's own activation identity (Apple's device certificate + its private key, saved from
 * iOS 12 on the same phone) in the keychain slot iOS 6's lockdownd loads at start. Prints no private values.
 *   putid add < id.bin   (4 byte big-endian length, certificate DER, then the key as PKCS#1 DER); never replaces one
 *   putid show | putid remove (the undo) */
#include <Security/Security.h>
#include <stdio.h>
#include <string.h>
extern SecKeyRef SecKeyCreateRSAPrivateKey(CFAllocatorRef, const uint8_t *, CFIndex, uint32_t);
extern SecIdentityRef SecIdentityCreate(CFAllocatorRef, SecCertificateRef, SecKeyRef);

static CFMutableDictionaryRef slot(void) {
    CFMutableDictionaryRef q = CFDictionaryCreateMutable(0, 0, &kCFTypeDictionaryKeyCallBacks, &kCFTypeDictionaryValueCallBacks);
    CFDictionarySetValue(q, kSecAttrAccessGroup, CFSTR("lockdown-identities"));
    CFDictionarySetValue(q, kSecAttrLabel, CFSTR("com.apple.lockdown.identity.activation"));
    return q;
}
static OSStatus find(SecIdentityRef *id) {
    CFMutableDictionaryRef q = slot();
    CFDictionarySetValue(q, kSecClass, kSecClassIdentity); CFDictionarySetValue(q, kSecReturnRef, kCFBooleanTrue);
    return SecItemCopyMatching(q, (CFTypeRef *)id);
}
static int matches(SecIdentityRef id) {   /* does the key belong to the certificate? */
    SecCertificateRef c = 0; SecKeyRef k = 0; SecTrustRef t = 0; SecTrustResultType r; uint8_t d[20] = {0x5a}, s[512]; size_t n = sizeof s;
    if (SecIdentityCopyCertificate(id, &c) || SecIdentityCopyPrivateKey(id, &k)) return 0;
    if (SecTrustCreateWithCertificates(c, SecPolicyCreateBasicX509(), &t) || SecTrustEvaluate(t, &r)) return 0;
    SecKeyRef p = SecTrustCopyPublicKey(t);
    return p && !SecKeyRawSign(k, kSecPaddingPKCS1SHA1, d, sizeof d, s, &n) && !SecKeyRawVerify(p, kSecPaddingPKCS1SHA1, d, sizeof d, s, n);
}
int main(int argc, char **argv) {
    const char *do_ = argc > 1 ? argv[1] : "show"; SecIdentityRef id = 0; OSStatus r = find(&id);
    if (r && r != errSecItemNotFound) { printf("keychain error %d\n", (int)r); return 1; }
    if (!strcmp(do_, "add")) {
        static uint8_t b[16384]; size_t n = fread(b, 1, sizeof b, stdin), c = n > 4 ? (size_t)b[0] << 24 | b[1] << 16 | b[2] << 8 | b[3] : 0;
        if (id) { printf("there is already an identity: left alone\n"); return 1; }
        if (!c || n == sizeof b || c >= n - 4) { printf("bad input\n"); return 1; }
        SecCertificateRef cert = SecCertificateCreateWithData(0, CFDataCreate(0, b + 4, c));
        SecKeyRef key = SecKeyCreateRSAPrivateKey(0, b + 4 + c, n - 4 - c, 1 /* PKCS#1 */);
        SecIdentityRef new = cert && key ? SecIdentityCreate(0, cert, key) : 0;
        memset(b, 0, sizeof b);
        if (!new || !matches(new)) { printf("the key and certificate do not belong together: nothing added\n"); return 1; }
        CFMutableDictionaryRef q = slot(); CFDictionarySetValue(q, kSecValueRef, new);
        if ((r = SecItemAdd(q, 0))) { printf("add failed %d\n", (int)r); return 1; }
        r = find(&id);
    } else if (!strcmp(do_, "remove") && id) {
        CFMutableDictionaryRef q = CFDictionaryCreateMutable(0, 0, &kCFTypeDictionaryKeyCallBacks, &kCFTypeDictionaryValueCallBacks);
        CFDictionarySetValue(q, kSecValueRef, id); r = SecItemDelete(q); printf("removed %d\n", (int)r); return r != 0;
    }
    printf("identity: %s\n", !id ? "none" : matches(id) ? "there, key matches certificate" : "there, but key and certificate do NOT match");
    return !id;
}
