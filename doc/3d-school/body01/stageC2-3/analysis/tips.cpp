// Input is sorted by increasing Blender Z. A triangle's edges only join
// at their higher endpoint in the sublevel sweep. Branches die at exact vertices.
#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <cassert>
#include <vector>
using std::vector;
int main(){
    uint32_t n,m;
    assert(fread(&n,4,1,stdin)==1 && fread(&m,4,1,stdin)==1);
    vector<uint32_t> index(m*3);
    assert(fread(index.data(),4,index.size(),stdin)==index.size());
    vector<uint32_t> counts(n+1,0),neighbors(3*m);
    auto walk=[&](auto onEdge){
        for(uint32_t i=0;i<m;i++)for(int k=0;k<3;k++){
            uint32_t a=index[i*3+k],b=index[i*3+(k+1)%3];
            if(a>b)std::swap(a,b);
            assert(a<b && b<n);
            onEdge(a,b);
        }
    };
    walk([&](uint32_t a,uint32_t b){counts[b+1]++;});
    for(uint32_t i=1;i<=n;i++)counts[i]+=counts[i-1];
    auto head=counts;
    walk([&](uint32_t a,uint32_t b){neighbors[head[b]++]=a;});
    vector<uint32_t> parent(n);
    auto find=[&](uint32_t i){
        while(parent[i]!=i){parent[i]=parent[parent[i]];i=parent[i];}
        return i;
    };
    vector<uint32_t> events;
    for(uint32_t i=0;i<n;i++){
        parent[i]=i;
        for(uint32_t j=counts[i];j<counts[i+1];j++){
            auto a=find(neighbors[j]),b=find(i);
            if(a==b)continue;
            if(b<a)std::swap(a,b);
            if(b!=i)events.insert(events.end(),{b,a,i});
            parent[b]=a;
        }
    }
    for(uint32_t i=0;i<n;i++)if(parent[i]==i)events.insert(events.end(),{i,i,i});
    fwrite(events.data(),4,events.size(),stdout);
}

