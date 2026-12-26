// Reuse the checked E02 read-only surface auditor and its exact direction signs.
#include "../../../E02/qa/surface/surface.cpp"

namespace adjacent {
inline bool sector(V p, V u, V v, V ray, int ax) {
    return nonnegative_or_nonpositive(orient2(p,u,v,ax),
        orient2(p,u,ray,ax),orient2(p,ray,v,ax));
}

// Triangles (p,u,v) and (p,w,t) share *only* p.  Their intersection
// contains a nontrivial segment iff the two closed angle sectors share
// a ray. In distinct planes use the signs of the four coefficients of
// direction nA x nB in the two bases (u-p,v-p) and (w-p,t-p).
inline bool common_ray(V p,V u,V v,V w,V t) {
    const double wA=orient3(p,u,v,w),tA=orient3(p,u,v,t);
    if (wA==0 && tA==0) {
        V a[3]={p,u,v};
        int ax=Tri(a,{0,1,2}).normal().dominant();
        return sector(p,u,v,w,ax) || sector(p,u,v,t,ax) ||
               sector(p,w,t,u,ax) || sector(p,w,t,v,ax);
    }
    if (!opposite(wA,tA) && wA && tA) return false;
    const double uB=orient3(p,w,t,u),vB=orient3(p,w,t,v);
    return (tA>=0 && wA<=0 && uB>=0 && vB<=0) ||
           (tA<=0 && wA>=0 && uB<=0 && vB>=0);
}

// Adjacent triangles spanning distinct planes meet exactly on the
// expected edge. In one plane, the third vertices must be on opposite
// sides of that edge.
inline bool shared_edge_overlap(V p,V q,V a,V b) {
    if (orient3(p,q,a,b)!=0) return false;
    V tri[3]={p,q,a};
    int ax=Tri(tri,{0,1,2}).normal().dominant();
    return !opposite(orient2(p,q,a,ax),orient2(p,q,b,ax));
}
}

// Inputs are validated non-degenerate binary32 triangles. Counters:
// shared-point tested, shared-edge tested, point defect, edge defect,
// duplicate faces (already rejected by inspect_surface), sample count.
// Each sample is [face A, face B, number of shared vertices].
extern "C" int audit_adjacent(const V* v, const Face* f, u32 nv, u32 nf,
                             u64* stats, u32* samples, u32 capacity) {
    if (!nv || !nf || nf>100000000 || nv>100000000) return 1;
    try {
        vector<u32> starts(nv+1);
        for (u32 i=0;i<nf;++i) for (u32 p:f[i].s) {
            if (p>=nv) return 2;
            ++starts[p+1];
        }
        std::partial_sum(starts.begin(),starts.end(),starts.begin());
        vector<u32> incident(3*nf);
        {
            vector<u32> next=starts;
            for (u32 i=0;i<nf;++i) for (u32 k=0;k<3;++k)
                incident[next[f[i][k]]++]=i*3+k;
        }
        std::fill_n(stats,6,u64(0));
        for (u32 p=0;p<nv;++p) {
            for (u32 i=starts[p];i<starts[p+1];++i) {
                u32 ci=incident[i],a=ci/3;
                u32 u=f[a][(ci+1)%3],h=f[a][(ci+2)%3];
                for (u32 j=i+1;j<starts[p+1];++j) {
                    u32 cj=incident[j],b=cj/3;
                    u32 w=f[b][(cj+1)%3],t=f[b][(cj+2)%3];
                    bool common_u=(u==w || u==t), common_h=(h==w || h==t);
                    // Exactly once per unordered pair at the least shared id.
                    if ((common_u && u<p) || (common_h && h<p)) continue;
                    if (common_u && common_h) {++stats[4];continue;}
                    u32 edge=common_u || common_h;
                    ++stats[edge];
                    bool bad;
                    if (edge) {
                        u32 q=common_u?u:h;
                        bad=adjacent::shared_edge_overlap(v[p],v[q],v[common_u?h:u],v[q==w?t:w]);
                    } else {
                        bad=adjacent::common_ray(v[p],v[u],v[h],v[w],v[t]);
                    }
                    if (bad) {
                        ++stats[2+edge];
                        if (stats[5]<capacity) {
                            u32 *out=samples+3*(stats[5]++);
                            out[0]=a;out[1]=b;out[2]=1+edge;
                        }
                    }
                }
            }
        }
        return 0;
    } catch (const std::bad_alloc&) {return 3;} catch (...) {return 4;}
}
