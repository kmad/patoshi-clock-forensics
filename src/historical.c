// Offline 2009 header audit. ARMv8 SHA-2. Returns possible hits (final 32 bits zero).
// Python verifies every candidate against the full target, including endianness.
#include <arm_neon.h>
#include <stdint.h>
#include <string.h>
typedef uint32x4_t V;
static const uint32_t K[64]={
 0x428a2f98,0x71374491,0xb5c0fbcf,0xe9b5dba5,0x3956c25b,0x59f111f1,0x923f82a4,0xab1c5ed5,
 0xd807aa98,0x12835b01,0x243185be,0x550c7dc3,0x72be5d74,0x80deb1fe,0x9bdc06a7,0xc19bf174,
 0xe49b69c1,0xefbe4786,0x0fc19dc6,0x240ca1cc,0x2de92c6f,0x4a7484aa,0x5cb0a9dc,0x76f988da,
 0x983e5152,0xa831c66d,0xb00327c8,0xbf597fc7,0xc6e00bf3,0xd5a79147,0x06ca6351,0x14292967,
 0x27b70a85,0x2e1b2138,0x4d2c6dfc,0x53380d13,0x650a7354,0x766a0abb,0x81c2c92e,0x92722c85,
 0xa2bfe8a1,0xa81a664b,0xc24b8b70,0xc76c51a3,0xd192e819,0xd6990624,0xf40e3585,0x106aa070,
 0x19a4c116,0x1e376c08,0x2748774c,0x34b0bcb5,0x391c0cb3,0x4ed8aa4a,0x5b9cca4f,0x682e6ff3,
 0x748f82ee,0x78a5636f,0x84c87814,0x8cc70208,0x90befffa,0xa4506ceb,0xbef9a3f7,0xc67178f2};
typedef struct { V a,b; } State;
static const State IV={{0x6a09e667,0xbb67ae85,0x3c6ef372,0xa54ff53a},
                       {0x510e527f,0x9b05688c,0x1f83d9ab,0x5be0cd19}};
static inline __attribute__((always_inline)) State compress(State s,V w0,V w1,V w2,V w3){
    V a=s.a,b=s.b,w[]={w0,w1,w2,w3};
    #pragma clang loop unroll(full)
    for(int j=0;j<16;j++){
        int i=j&3;
        V x=w[i]+vld1q_u32(K+4*j);
        V old=a;
        a=vsha256hq_u32(a,b,x);
        b=vsha256h2q_u32(b,old,x);
        if(j<12) w[i]=vsha256su1q_u32(vsha256su0q_u32(w[i],w[(i+1)&3]),w[(i+2)&3],w[(i+3)&3]);
    }
    return (State){a+s.a,b+s.b};
}
static inline V load(const uint8_t* b){
    return vreinterpretq_u32_u8(vrev32q_u8(vld1q_u8(b)));
}
int examine(const uint8_t *header,uint32_t low,uint32_t high,uint32_t *buf){
    // Only difficulty-one, version-one mainnet-era research inputs.
    uint32_t version,bits,stamp;
    memcpy(&version,header,4); memcpy(&bits,header+72,4); memcpy(&stamp,header+68,4);
    if(version!=1 || bits!=0x1d00ffff || stamp<1231006505 || stamp>=1262304000 || low>=high) return -1;
    State m=compress(IV,load(header),load(header+16),load(header+32),load(header+48));
    V w=load(header+64),pad={0x80000000,0,0,0},zero={0};
    int count=0;
    for(uint32_t k=low;k<high;k++){
        w[3]=k;
        State x=compress(m,w,pad,zero,(V){0,0,0,640});
        State y=compress(IV,x.a,x.b,pad,(V){0,0,0,256});
        if(y.b[3]==0){
            if(count==32)return -2;
            buf[count++]=k;
        }
    }
    return count;
}
