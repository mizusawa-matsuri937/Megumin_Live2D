// Overflow fallback for intentionally tiny nonzero coordinates near the symmetry plane.
// Integer = exact float32 value * 2^149. Finite inputs need <=277 magnitude bits.
// Every SAT determinant fits in 3*278+3=837 bits. The 896-bit two's-complement
// operations below are used only for the signed comparisons of the C2 geometry predicates.
struct Wide {
    std::array<uint64_t,14> v{};
    explicit operator bool()const {for(auto n:v)if(n)return true;return false;}
    Wide(int64_t x=0) { if(x<0)v.fill(~0ull);v[0]=uint64_t(x); }
    friend Wide operator+(const Wide& a,const Wide& b){
        Wide r;__uint128_t t=0;
        for(int i=0;i<14;i++){t+=__uint128_t(a.v[i])+b.v[i];r.v[i]=uint64_t(t);t>>=64;}
        return r;
    }
    friend Wide operator-(const Wide& a,const Wide& b){
        Wide t;for(int i=0;i<14;i++)t.v[i]=~b.v[i];
        return a+t+1;
    }
    friend Wide operator*(const Wide& a,const Wide& b){
        Wide r;
        for(int i=0;i<14;i++){
            if(!a.v[i])continue;
            __uint128_t t=0;
            for(int j=0;j+i<14;j++){
                t+=__uint128_t(a.v[i])*b.v[j]+r.v[i+j];
                r.v[i+j]=uint64_t(t);t>>=64;
            }
        }
        return r;
    }
    friend bool operator==(const Wide& a,const Wide& b){return a.v==b.v;}
    friend bool operator<(const Wide& a,const Wide& b){
        if((a.v[13]^b.v[13])>>63)return bool(a.v[13]>>63);
        for(int i=13;i>=0;i--)if(a.v[i]!=b.v[i])return a.v[i]<b.v[i];
        return false;
    }
    friend bool operator<=(const Wide& a,const Wide& b){return !(b<a);}
    friend bool operator>=(const Wide& a,const Wide& b){return !(a<b);}
    friend bool operator>(const Wide& a,const Wide& b){return b<a;}
    static Wide from_bits(uint32_t bits){
        unsigned e=(bits>>23)&255,s=e?e-1:0;
        assert(e<255);
        uint64_t m=(bits&0x7fffff)|(e?0x800000:0);
        Wide r;r.v[s/64]=m<<(s%64);
        if(s%64)r.v[s/64+1]=m>>(64-s%64);
        return bits>>31?Wide(0)-r:r;
    }
    static Wide from_sorted(int32_t code){
        return from_bits(code>=0?uint32_t(code):0x80000000u|uint32_t(-code));
    }
};
