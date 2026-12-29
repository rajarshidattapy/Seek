// Finding files and cutting their text into chunks.
#include "seek.h"

#include <algorithm>
#include <array>
#include <fstream>

namespace fs = std::filesystem;

namespace {

constexpr std::size_t chunk_bytes = 1200;
constexpr std::array<std::string_view, 8> excluded = {
    ".git", "node_modules", "target", "build", "dist", ".venv", "__pycache__", ".seek"};
constexpr std::array<std::string_view, 15> extensions = {
    "txt", "md", "log", "json", "toml", "yaml", "yml", "py", "js", "ts", "rs", "cpp", "h", "blood", "rattle"};

template <class List>
bool contains(const List& list, std::string_view value) {
    return std::ranges::find(list, value) != list.end();
}

bool is_candidate(std::string_view name) {
    const auto dot = name.rfind('.');
    if (dot == std::string_view::npos || dot == 0) return false;
    std::string extension(name.substr(dot + 1));
    for (char& c : extension) {
        if (c >= 'A' && c <= 'Z') c += 'a' - 'A';
    }
    return contains(extensions, extension);
}

void walk(const fs::path& dir, const std::string& parent, std::vector<std::string>& paths, std::error_code& error) {
    for (fs::directory_iterator it(dir, error), end; !error && it != end; it.increment(error)) {
        std::string name;
#ifdef _WIN32
        try {
            const auto utf8 = it->path().filename().u8string();
            name.assign(utf8.begin(), utf8.end());
        } catch (const std::system_error&) {
            continue;  // Not valid UTF-16.
        }
#else
        name = it->path().filename().string();
#endif
        if (!is_utf8(name)) continue;
        // symlink_status() does not follow links, so symlinks and junctions have types of their own.
        std::error_code ignored;
        const auto type = it->symlink_status(ignored).type();
        if (type == fs::file_type::directory) {
            // An unreadable subdirectory is ignored. Only the root must be readable.
            if (!contains(excluded, name)) walk(it->path(), parent + name + '/', paths, ignored);
        } else if (type == fs::file_type::regular && is_candidate(name)) {
            paths.push_back(parent + name);
        }
    }
}

std::string normalise(std::string_view bytes) {
    if (bytes.starts_with("\xef\xbb\xbf")) bytes.remove_prefix(3);
    std::string text;
    text.reserve(bytes.size());
    for (std::size_t i = 0; i < bytes.size(); ++i) {
        if (bytes[i] == '\r' && i + 1 < bytes.size() && bytes[i + 1] == '\n') continue;
        text += bytes[i];
    }
    return text;
}

void chunk(std::string_view text, std::uint32_t file, std::vector<Chunk>& chunks) {
    const auto push = [&](std::string_view piece, std::uint32_t line) {
        piece = trim(piece);
        if (!piece.empty()) chunks.push_back({file, line, std::string(piece)});
    };

    // The pending chunk is text[start, at), and it begins on line `first`.
    std::size_t start = 0;
    std::size_t at = 0;
    std::uint32_t first = 1;
    for (std::uint32_t number = 1; at < text.size(); ++number) {
        const auto newline = text.find('\n', at);
        const auto end = newline == std::string_view::npos ? text.size() : newline + 1;
        auto line = text.substr(at, end - at);
        if (at - start + line.size() > chunk_bytes) {
            push(text.substr(start, at - start), first);
            start = at;
        }
        if (start == at) first = number;
        at = end;
        if (line.size() > chunk_bytes) {
            while (!line.empty()) {
                const auto piece = prefix(line, chunk_bytes);
                push(piece, number);
                line.remove_prefix(piece.size());
            }
            start = at;
        }
    }
    push(text.substr(start), first);
}

}  // namespace

fs::path to_path(std::string_view utf8) {
    return fs::path(std::u8string(utf8.begin(), utf8.end()));
}

std::string read_file(const fs::path& path) {
    std::ifstream in(path, std::ios::binary | std::ios::ate);
    if (!in) throw Error("cannot open file");
    const std::streamoff size = in.tellg();
    if (size < 0) throw Error("cannot read file");
    std::string bytes(static_cast<std::size_t>(size), '\0');
    in.seekg(0);
    if (!in.read(bytes.data(), size)) throw Error("cannot read file");
    return bytes;
}

bool is_space(char c) {
    return c == ' ' || (c >= '\t' && c <= '\r');
}

std::string_view trim(std::string_view text) {
    while (!text.empty() && is_space(text.front())) text.remove_prefix(1);
    while (!text.empty() && is_space(text.back())) text.remove_suffix(1);
    return text;
}

// The longest prefix of at most `limit` bytes that ends on a character boundary.
std::string_view prefix(std::string_view text, std::size_t limit) {
    if (text.size() <= limit) return text;
    while ((static_cast<unsigned char>(text[limit]) & 0xc0) == 0x80) --limit;
    return text.substr(0, limit);
}

bool is_utf8(std::string_view text) {
    const auto byte = [&](std::size_t i) -> unsigned { return i < text.size() ? static_cast<unsigned char>(text[i]) : 0; };
    const auto tail = [&](std::size_t i) { return (byte(i) & 0xc0) == 0x80; };
    for (std::size_t i = 0; i < text.size();) {
        const unsigned a = byte(i);
        const unsigned b = byte(i + 1);
        if (a < 0x80) {
            i += 1;
        } else if (a >= 0xc2 && a <= 0xdf && tail(i + 1)) {
            i += 2;
        } else if ((a & 0xf0) == 0xe0 && tail(i + 1) && tail(i + 2) && !(a == 0xe0 && b < 0xa0) &&
                   !(a == 0xed && b >= 0xa0)) {
            i += 3;
        } else if (a >= 0xf0 && a <= 0xf4 && tail(i + 1) && tail(i + 2) && tail(i + 3) && !(a == 0xf0 && b < 0x90) &&
                   !(a == 0xf4 && b >= 0x90)) {
            i += 4;
        } else {
            return false;
        }
    }
    return true;
}

Scan scan(const fs::path& root, std::uint64_t max_size) {
    std::vector<std::string> paths;
    std::error_code error;
    walk(root, "", paths, error);
    if (error) throw Error("cannot read the root directory: " + error.message());
    std::ranges::sort(paths);  // char_traits compares bytes as unsigned.

    Scan result;
    for (auto& path : paths) {
        const auto before = result.chunks.size();
        const auto full = root / to_path(path);
        const auto size = fs::file_size(full, error);
        if (!error && size <= max_size) {
            try {
                const auto bytes = read_file(full);
                if (bytes.find('\0') == std::string::npos && is_utf8(bytes)) {
                    chunk(normalise(bytes), static_cast<std::uint32_t>(result.files.size()), result.chunks);
                }
            } catch (const Error&) {
                // Skipped below, like any file without chunks.
            }
        }
        if (result.chunks.size() == before) {
            ++result.skipped;
        } else {
            result.files.push_back({std::move(path), size});
        }
    }
    return result;
}
