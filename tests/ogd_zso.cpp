// SPDX-License-Identifier: Zlib
// Standalone test: c++ -std=c++17 -pthread tests/ogd_zso.cpp -o /tmp/ogd-zso-test
// Run: /tmp/ogd-zso-test
#include "../runtime/src/ogd_zso.hpp"
#include <cassert>
#include <vector>
int main() {
    // Two sectors: one raw, one LZ4 encoded (2043 A bytes then five literals).
    std::vector<unsigned char> data(36);
    auto put = [&](unsigned pos, unsigned value) {
        for (unsigned j=0;j<4;++j) data[pos+j]=(value>>(8*j))&255;
    };
    std::memcpy(data.data(),"ZISO",4);
    put(4,24); put(8,4096); put(16,2048); data[20]=1;
    put(24,0x80000000u|36); put(28,36+2048);
    data.insert(data.end(),2048,0x42);
    // one literal, offset 1, match length 2042, then five literals.
    data.insert(data.end(),{0x1f,'A',1,0});
    unsigned extra=2042-19;
    while(extra>=255){data.push_back(255);extra-=255;}
    data.push_back(extra);
    data.insert(data.end(),{0x50,'1','2','3','4','5'});
    put(32,unsigned(data.size()));
    auto* f=std::tmpfile();
    assert(f);
    assert(std::fwrite(data.data(),1,data.size(),f)==data.size());
    ps2::disc::ZsoReader reader(f);
    assert(reader.init(data.size()));
    std::vector<unsigned char> out(4096);
    assert(reader.read(0,out.data(),out.size())==out.size());
    for(unsigned i=0;i<2048;++i) assert(out[i]==0x42);
    for(unsigned i=2048;i<4091;++i) assert(out[i]=='A');
    assert(std::memcmp(out.data()+4091,"12345",5)==0);
    unsigned char cross[12];
    assert(reader.read(2044,cross,12)==12);
    for(unsigned i=0;i<4;++i) assert(cross[i]==0x42);
    for(unsigned i=4;i<12;++i) assert(cross[i]=='A');
    assert(reader.read(4094,cross,12)==2);
    assert(reader.read(4096,cross,12)==0);
    ps2::disc::ZsoReader truncated(f);
    assert(!truncated.init(data.size()-1));
    std::fclose(f);
}
