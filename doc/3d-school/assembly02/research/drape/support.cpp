// Minimum projected clearances and their local derivatives, at real triangle contacts.
#include "../../../assembly01/research/collision/tri.cpp"
struct Supports {
    const BVH &a,&b;
    double *dst;
    static double slope(V n){return n.z/n.x;}
    // For variable rotations in XZ, Y stays fixed. Derivative with respect to
    // the hair's local (x,z) shift at a point of support is (1, n_z/n_x).
    void take(int kk,int k,V u,double gap,double dz){
        if(!isfinite(gap) || !isfinite(dz)) return;
        int bin=std::clamp(int((960.-u.z)/4.),0,39);
        double *p = dst+7*bin;
        if(gap<p[0]){p[0]=gap;p[1]=u.x;p[2]=u.y;p[3]=u.z;p[4]=dz;p[5]=kk;p[6]=k;}
    }
    void scan(int kk,int k,const T& l,const T &r){
        for(auto p:l.p)take(kk,k,p,p.x-Depth::inside(p,r),slope(r.n));
        for(auto q:r.p){double x=Depth::inside(q,l);take(kk,k,{x,q.y,q.z},x-q.x,slope(l.n));}
        for(int i=0;i<3;i++)for(int j=0;j<3;j++){
            V p=l.p[i],q=r.p[j],u=l.p[(i+1)%3]-p,v=r.p[(j+1)%3]-q,d=q-p;
            double den=Depth::det(u,v);if(!den)continue;
            double s=Depth::det(d,v)/den,t=Depth::det(d,u)/den;
            if(s<0||s>1||t<0||t>1)continue;
            V x=p+u*s;
            take(kk,k,x,x.x-(q.x+v.x*t),slope(u.cross(v)));
        }
    }
    void step(int u,int w){
        const auto& l=a.tree[u];const auto& r=b.tree[w];
        if(!Depth::projected(l,r)||l.lo.x-r.hi.x>=6.)return;
        if(l.leaf()&&r.leaf()){
            for(int i=l.first;i<l.last;i++){
                T t=a.tri(i);Box tb=t.box();if(!Depth::projected(tb,r)||tb.lo.x-r.hi.x>=6.)continue;
                for(int j=r.first;j<r.last;j++){T s=b.tri(j);Box sb=s.box();if(Depth::projected(tb,sb)&&tb.lo.x-sb.hi.x<6.)scan(a.id[i],b.id[j],t,s);}
            }
            return;
        }
        if(l.leaf()||(!r.leaf()&&(r.hi-r.lo).sq()>(l.hi-l.lo).sq())){step(u,r.l);step(u,r.r);}
        else{step(l.l,w);step(l.r,w);}
    }
};
extern "C" void contacts(BVH* a,const V* v,const BVH* b,double *dst){
    double m[]={1.,0.,0.,0.,0.,1.,0.,0.,0.,0.,1.,0.};
    a->move(v,m);
    Supports s{*a,*b,dst};
    s.step(0,0);
}
