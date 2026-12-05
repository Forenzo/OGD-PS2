// SPDX-License-Identifier: Zlib
#pragma once
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <algorithm>
#include <array>
#include <vector>
#include <mutex>

namespace ps2::disc {
// ZISO v1, 2048-byte independent LZ4 blocks. Offsets are little endian.
class ZsoReader {
    static constexpr unsigned block = 2048;
    static constexpr std::uint32_t mask = 0x7fffffffu;
    std::FILE* file_;
    std::vector<std::uint32_t> index_;
    unsigned shift_ = 0;
    std::uint64_t size_ = 0;
    std::mutex mutex_;
    std::array<unsigned char, block> decoded_{};
    std::uint64_t cached_ = UINT64_MAX;
    static std::uint32_t le(const unsigned char* p) {
        return std::uint32_t(p[0]) | (std::uint32_t(p[1]) << 8) |
            (std::uint32_t(p[2]) << 16) | (std::uint32_t(p[3]) << 24);
    }
    bool at(std::uint64_t pos, void* dst, std::size_t n) {
#ifdef _WIN32
        if (_fseeki64(file_, static_cast<long long>(pos), SEEK_SET)) return false;
#else
        if (fseeko(file_, static_cast<off_t>(pos), SEEK_SET)) return false;
#endif
        return std::fread(dst, 1, n, file_) == n;
    }
    std::uint64_t offset(std::uint32_t v) const {
        return std::uint64_t(v & mask) << shift_;
    }
    // Bounded raw LZ4 block decoder; trailing alignment bytes are ignored
    // only after the final literal sequence fills the expected output.
    static bool decode(const unsigned char* p, std::size_t n, unsigned char* out) {
        std::size_t i = 0, o = 0;
        auto length = [&](unsigned base, std::size_t& len) {
            len = base;
            if (base == 15) {
                unsigned v;
                do {
                    if (i == n) return false;
                    v = p[i++];
                    len += v;
                    if (len > block) return false;
                } while (v == 255);
            }
            return true;
        };
        while (i < n) {
            unsigned token = p[i++];
            std::size_t literals, match;
            if (!length(token >> 4, literals) || literals > n-i || literals > block-o) return false;
            std::memcpy(out+o, p+i, literals);
            i += literals; o += literals;
            if (o == block) return (token & 15) == 0;
            if (n-i < 2) return false;
            unsigned distance = p[i] | (unsigned(p[i+1]) << 8);
            i += 2;
            if (!distance || distance > o || !length(token & 15, match)) return false;
            match += 4;
            if (match > block-o) return false;
            while (match--) { out[o] = out[o-distance]; ++o; }
        }
        return false;
    }
    bool load(std::uint64_t sector) {
        if (cached_ == sector) return true;
        cached_ = UINT64_MAX;
        auto v = index_[sector];
        auto pos = offset(v);
        auto span = offset(index_[sector+1]) - pos;
        if (v & ~mask) {
            if (span < block || !at(pos, decoded_.data(), block)) return false;
        } else {
            std::array<unsigned char, block + 256> input{};
            if (!span || span > input.size() || !at(pos, input.data(), std::size_t(span))
                || !decode(input.data(), std::size_t(span), decoded_.data())) return false;
        }
        cached_ = sector;
        return true;
    }
public:
    explicit ZsoReader(std::FILE* file): file_(file) {}
    bool init(std::uint64_t physical) {
        unsigned char h[24];
        if (!at(0, h, sizeof h) || std::memcmp(h,"ZISO",4) ||
            le(h+4)!=24 || le(h+16)!=block || h[20]!=1 || h[21]>8) return false;
        shift_=h[21];
        size_=std::uint64_t(le(h+8)) | (std::uint64_t(le(h+12)) << 32);
        if (!size_ || size_%block || size_ > (16ull<<30)) return false;
        auto count = size_/block+1;
        if (24+count*4 > physical) return false;
        index_.resize(std::size_t(count));
        std::vector<unsigned char> bytes(std::size_t(count*4));
        if (!at(24, bytes.data(), bytes.size())) return false;
        for (std::size_t j=0;j<index_.size();++j) index_[j]=le(bytes.data()+j*4);
        if (offset(index_.front()) < 24+count*4 || offset(index_.back()) > physical) return false;
        for (std::size_t j=0;j+1<index_.size();++j) {
            auto a=offset(index_[j]), b=offset(index_[j+1]);
            if (b<=a || b-a>block+256 || ((index_[j]&~mask) && b-a<block)) return false;
        }
        return true;
    }
    std::uint64_t size() const { return size_; }
    std::size_t read(std::uint64_t pos, void* dst, std::size_t n) {
        std::lock_guard<std::mutex> lock(mutex_);
        if (pos>=size_) return 0;
        n=std::size_t(std::min<std::uint64_t>(n,size_-pos));
        std::size_t done=0;
        auto* out=static_cast<unsigned char*>(dst);
        while (done<n) {
            auto sector=pos/block;
            auto off=std::size_t(pos%block);
            auto take=std::min(n-done,block-off);
            if (!load(sector)) return done;
            std::memcpy(out+done,decoded_.data()+off,take);
            pos+=take; done+=take;
        }
        return done;
    }
};
}
