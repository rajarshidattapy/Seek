// Everything the parts of Seek share. docs/contract.md describes the behaviour.
#pragma once

#include <cstddef>
#include <cstdint>
#include <filesystem>
#include <optional>
#include <span>
#include <stdexcept>
#include <string>
#include <string_view>
#include <utility>
#include <variant>
#include <vector>

// A failure to report to the user.
struct Error : std::runtime_error {
    using std::runtime_error::runtime_error;
};

struct File {
    std::string path;
    std::uint64_t size;
};

struct Chunk {
    std::uint32_t file;
    std::uint32_t line;
    std::string text;
};

// index.cpp
struct Index {
    std::size_t dimensions = 0;
    std::string model;
    std::vector<File> files;
    std::vector<Chunk> chunks;
    std::vector<float> vectors;

    std::span<const float> vector(std::size_t chunk) const {
        return {vectors.data() + chunk * dimensions, dimensions};
    }
    void save(const std::filesystem::path& path) const;
    static Index load(const std::filesystem::path& path);
};

// scan.cpp
struct Scan {
    std::vector<File> files;
    std::vector<Chunk> chunks;
    std::size_t skipped = 0;
};
Scan scan(const std::filesystem::path& root, std::uint64_t max_size);
std::string_view prefix(std::string_view text, std::size_t limit);
std::string_view trim(std::string_view text);
bool is_space(char c);
bool is_utf8(std::string_view text);
// Paths are UTF-8 everywhere, which std::filesystem does not assume on Windows.
std::filesystem::path to_path(std::string_view utf8);
std::string read_file(const std::filesystem::path& path);

// json.cpp
struct Json {
    using Array = std::vector<Json>;
    using Object = std::vector<std::pair<std::string, Json>>;
    std::variant<std::nullptr_t, bool, double, std::string, Array, Object> value;

    // Each throws Error if the value is not of that kind.
    const Json& at(std::string_view key) const;
    double as_number() const;
    const std::string& as_string() const;
    const Array& as_array() const;
};
Json parse_json(std::string_view text);
void write_json_string(std::string& out, std::string_view text);
std::string quote(std::string_view text);

// embed.cpp
struct Input {
    std::string id;
    std::optional<std::string_view> title;  // Absent for a query.
    std::string_view text;
};
struct Response {
    std::string model;
    std::size_t dimensions = 0;
    double service_ms = 0;
    std::vector<float> vectors;  // One vector after another.
};
Response embed(std::span<const Input> inputs);
bool service_healthy();

// search.cpp
struct Hit {
    std::size_t chunk;
    float score;
};
std::vector<float> similarity(const Index& index, std::span<const float> query);
std::vector<Hit> rank(const Index& index, std::span<const float> scores, std::size_t top_k);
std::string excerpt(std::string_view text);
