// Independent audit of historical 2009 SHA-256d searches with OpenSSL 3.
// Deliberately re-hash the entire 80-byte input for each candidate. No
// midstate, hardware intrinsics, or low-word screening in this file.
#define OPENSSL_SUPPRESS_DEPRECATED
#include <openssl/sha.h>
#include <stdint.h>
#include <string.h>

int historical_reference(const unsigned char prefix[76], unsigned lane,
                         uint32_t *nonces, uint32_t width) {
    const uint32_t W=163840000;
    unsigned char buf[80], first[32], hash[32];
    const unsigned char target[32] = {0,0,0,0,255,255};
    if (memcmp(prefix,"\x01\0\0\0",4) || memcmp(prefix+72,"\xff\xff\0\x1d",4)
        || lane>5 || width>W) return -1;
    uint32_t timestamp = (uint32_t)prefix[68] | ((uint32_t)prefix[69]<<8)
                       | ((uint32_t)prefix[70]<<16) | ((uint32_t)prefix[71]<<24);
    if (timestamp < 1231006505 || timestamp >= 1262304000) return -2;
    memcpy(buf,prefix,76);
    int n=0;
    for (uint32_t nonce=W*lane; nonce<W*lane+width; ++nonce) {
        buf[76]=nonce>>24; buf[77]=nonce>>16; buf[78]=nonce>>8; buf[79]=nonce;
        SHA256_CTX ctx;
        if (!SHA256_Init(&ctx) || !SHA256_Update(&ctx,buf,sizeof buf) || !SHA256_Final(first,&ctx)
            || !SHA256_Init(&ctx) || !SHA256_Update(&ctx,first,32) || !SHA256_Final(hash,&ctx))
            return -3;
        int cmp=0;
        for (int j=0;j<32;++j) {
            cmp=(int)hash[31-j]-(int)target[j];
            if (cmp) break;
        }
        if (cmp<=0) {
            if (n>=32) return -4;
            nonces[n++]=nonce;
        }
    }
    return n;
}
