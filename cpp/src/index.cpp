// The index file format.
#include "seek.h"

#include <bit>
#include <cstring>
#include <fstream>

namespace fs = std::filesystem;

// The format is little-endian, so on these machines values can be copied as they are.
static_assert(std::endian::native == std::endian::little);

namespace {

constexpr std::string_view magic = "SEEKIDX1";

template <class T>
void put(std::string& out, T value) {
    out.append(reinterpret_cast<const char*>(&value), sizeof value);
}

void put_string(std::string& out, std::string_view text) {
    put(out, static_cast<std::uint32_t>(text.size()));
    out += text;
}

struct Reader {
    std::string_view rest;

    std::string_view take(std::size_t count) {
        if (count > rest.size()) throw Error("truncated");
        const auto head = rest.substr(0, count);
        rest.remove_prefix(count);
        return head;
    }

    template <class T>
    T get() {
        T value;
        std::memcpy(&value, take(sizeof value).data(), sizeof value);
        return value;
    }

    std::string string() {
        const auto text = take(get<std::uint32_t>());
        if (!is_utf8(text)) throw Error("not UTF-8");
        return std::string(text);
    }
};

Index decode(std::string_view bytes) {
    Reader in{bytes};
    if (in.take(magic.size()) != magic) throw Error("bad magic");
    Index index;
    index.dimensions = in.get<std::uint32_t>();
    index.model = in.string();
    for (auto count = in.get<std::uint32_t>(); count > 0; --count) {
        std::string path = in.string();
        index.files.push_back({std::move(path), in.get<std::uint64_t>()});
    }
    for (auto count = in.get<std::uint32_t>(); count > 0; --count) {
        const auto file = in.get<std::uint32_t>();
        const auto line = in.get<std::uint32_t>();
        if (file >= index.files.size()) throw Error("bad file number");
        index.chunks.push_back({file, line, in.string()});
    }
    // Both factors fit in 32 bits, so the first product cannot overflow.
    const std::uint64_t values = std::uint64_t{index.chunks.size()} * index.dimensions;
    if (in.rest.size() % sizeof(float) != 0 || in.rest.size() / sizeof(float) != values) throw Error("bad size");
    index.vectors.resize(static_cast<std::size_t>(values));
    if (values > 0) std::memcpy(index.vectors.data(), in.rest.data(), in.rest.size());
    return index;
}

}  // namespace

void Index::save(const fs::path& path) const {
    std::string out(magic);
    put(out, static_cast<std::uint32_t>(dimensions));
    put_string(out, model);
    put(out, static_cast<std::uint32_t>(files.size()));
    for (const File& file : files) {
        put_string(out, file.path);
        put(out, file.size);
    }
    put(out, static_cast<std::uint32_t>(chunks.size()));
    for (const Chunk& chunk : chunks) {
        put(out, chunk.file);
        put(out, chunk.line);
        put_string(out, chunk.text);
    }
    out.append(reinterpret_cast<const char*>(vectors.data()), vectors.size() * sizeof(float));

    std::error_code error;
    if (path.has_parent_path()) fs::create_directories(path.parent_path(), error);
    if (error) throw Error("cannot create the index directory: " + error.message());
    std::ofstream file(path, std::ios::binary | std::ios::trunc);
    file.write(out.data(), static_cast<std::streamsize>(out.size()));
    file.close();
    if (!file) throw Error("cannot write the index");
}

Index Index::load(const fs::path& path) {
    std::string bytes;
    try {
        bytes = read_file(path);
    } catch (const Error&) {
        throw Error("cannot read the index");
    }
    try {
        return decode(bytes);
    } catch (const Error& error) {
        throw Error(std::string("not a valid index: ") + error.what());
    }
}
