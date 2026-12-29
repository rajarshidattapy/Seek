#include "seek.h"

#include <algorithm>
#include <charconv>
#include <chrono>
#include <cstdio>
#include <iostream>

#ifdef _WIN32
#define NOMINMAX
#include <windows.h>
#include <fcntl.h>
#include <io.h>
#endif

namespace {

constexpr std::string_view implementation = "cpp";
constexpr std::size_t batch_size = 32;
constexpr const char* usage = R"(usage:
  seek index --root <dir> [--index <file>] [--max-file-size <bytes>] [--json]
  seek search --query <text> [--top-k <n>] [--index <file>] [--json]
  seek status [--index <file>] [--json]
  seek benchmark [--iterations <n>] [--top-k <n>] [--index <file>] [--json])";

struct UsageError : std::runtime_error {
    using std::runtime_error::runtime_error;
};

struct Options {
    std::optional<std::string> root;
    std::optional<std::string> query;
    std::string index = ".seek/cpp.idx";
    std::uint64_t max_file_size = 1'048'576;
    std::size_t top_k = 10;
    std::size_t iterations = 200;
    bool json = false;
};

using Clock = std::chrono::steady_clock;

double ms_since(Clock::time_point start) {
    return std::chrono::duration<double, std::milli>(Clock::now() - start).count();
}

std::string fixed(double value, int decimals = 6) {
    char buffer[64];
    const auto result = std::to_chars(buffer, buffer + sizeof buffer, value, std::chars_format::fixed, decimals);
    return std::string(buffer, result.ptr);
}

// Builds one JSON object, field by field.
class Object {
public:
    Object& raw(std::string_view key, std::string_view value) {
        text_ += text_.empty() ? '{' : ',';
        write_json_string(text_, key);
        text_ += ':';
        text_ += value;
        return *this;
    }
    Object& text(std::string_view key, std::string_view value) { return raw(key, quote(value)); }
    Object& count(std::string_view key, std::uint64_t value) { return raw(key, std::to_string(value)); }
    Object& decimal(std::string_view key, double value) { return raw(key, fixed(value)); }
    Object& flag(std::string_view key, bool value) { return raw(key, value ? "true" : "false"); }
    std::string done() const { return text_ + '}'; }

private:
    std::string text_;
};

std::uint64_t number(const std::string& flag, const std::string& value, std::uint64_t least) {
    std::uint64_t result = 0;
    const char* end = value.data() + value.size();
    const auto [stop, error] = std::from_chars(value.data(), end, result);
    if (value.empty() || error != std::errc() || stop != end || result < least) {
        throw UsageError(flag + " needs a whole number of at least " + std::to_string(least));
    }
    return result;
}

Options parse_options(const std::vector<std::string>& args) {
    if (args.empty()) throw UsageError("missing command");
    const std::string& command = args[0];
    std::vector<std::string_view> allowed;
    if (command == "index") {
        allowed = {"--root", "--index", "--max-file-size"};
    } else if (command == "search") {
        allowed = {"--query", "--top-k", "--index"};
    } else if (command == "status") {
        allowed = {"--index"};
    } else if (command == "benchmark") {
        allowed = {"--iterations", "--top-k", "--index"};
    } else {
        throw UsageError("unknown command " + command);
    }

    Options options;
    for (std::size_t i = 1; i < args.size(); ++i) {
        const std::string& flag = args[i];
        if (flag == "--json") {
            options.json = true;
            continue;
        }
        if (std::ranges::find(allowed, flag) == allowed.end()) throw UsageError("unknown option " + flag);
        if (++i == args.size()) throw UsageError(flag + " needs a value");
        const std::string& value = args[i];
        if (flag == "--root") {
            options.root = value;
        } else if (flag == "--query") {
            options.query = value;
        } else if (flag == "--index") {
            options.index = value;
        } else if (flag == "--max-file-size") {
            options.max_file_size = number(flag, value, 0);
        } else if (flag == "--top-k") {
            options.top_k = static_cast<std::size_t>(number(flag, value, 1));
        } else {
            options.iterations = static_cast<std::size_t>(number(flag, value, 1));
        }
    }
    if (command == "index" && !options.root) throw UsageError("index needs --root");
    if (command == "search" && (!options.query || trim(*options.query).empty())) {
        throw UsageError("search needs a non-empty --query");
    }
    return options;
}

void run_index(const Options& options) {
    const auto total = Clock::now();
    Scan found = scan(to_path(*options.root), options.max_file_size);
    const double scan_ms = ms_since(total);

    auto start = Clock::now();
    double service_ms = 0;
    Index index;
    index.files = std::move(found.files);
    index.chunks = std::move(found.chunks);
    for (std::size_t first = 0; first < index.chunks.size(); first += batch_size) {
        const auto last = std::min(first + batch_size, index.chunks.size());
        std::vector<Input> inputs;
        for (auto i = first; i < last; ++i) {
            const Chunk& chunk = index.chunks[i];
            inputs.push_back({std::to_string(i), index.files[chunk.file].path, chunk.text});
        }
        Response response = embed(inputs);
        if (first == 0) {
            index.model = response.model;
            index.dimensions = response.dimensions;
        } else if (response.model != index.model || response.dimensions != index.dimensions) {
            throw Error("the embedding model changed while indexing");
        }
        index.vectors.insert(index.vectors.end(), response.vectors.begin(), response.vectors.end());
        service_ms += response.service_ms;
    }
    const double embed_ms = ms_since(start);

    start = Clock::now();
    index.save(to_path(options.index));
    const double write_ms = ms_since(start);
    const double total_ms = ms_since(total);

    if (options.json) {
        const auto timing = Object()
                                .decimal("scan", scan_ms)
                                .decimal("embed", embed_ms)
                                .decimal("service", service_ms)
                                .decimal("write", write_ms)
                                .decimal("total", total_ms)
                                .done();
        std::cout << Object()
                         .text("implementation", implementation)
                         .text("index", options.index)
                         .text("model", index.model)
                         .count("dimensions", index.dimensions)
                         .count("files_indexed", index.files.size())
                         .count("files_skipped", found.skipped)
                         .count("chunks", index.chunks.size())
                         .raw("timing_ms", timing)
                         .done()
                  << '\n';
    } else {
        std::cout << "Indexed " << index.files.size() << " files (" << index.chunks.size() << " chunks, "
                  << found.skipped << " skipped) in " << fixed(total_ms, 0) << " ms\nIndex: " << options.index << '\n';
    }
}

void run_search(const Options& options) {
    const auto total = Clock::now();
    const Index index = Index::load(to_path(options.index));
    const double load_ms = ms_since(total);

    double embed_ms = 0, service_ms = 0, similarity_ms = 0, ranking_ms = 0;
    std::vector<Hit> hits;
    if (!index.chunks.empty()) {
        auto start = Clock::now();
        const Input input{"q", std::nullopt, *options.query};
        const Response response = embed({&input, 1});
        embed_ms = ms_since(start);
        service_ms = response.service_ms;
        if (response.model != index.model || response.dimensions != index.dimensions) {
            throw Error("the index was built with a different model");
        }
        start = Clock::now();
        const auto scores = similarity(index, response.vectors);
        similarity_ms = ms_since(start);
        start = Clock::now();
        hits = rank(index, scores, options.top_k);
        ranking_ms = ms_since(start);
    }
    const double total_ms = ms_since(total);

    std::string results;
    for (std::size_t i = 0; i < hits.size(); ++i) {
        const Chunk& chunk = index.chunks[hits[i].chunk];
        const std::string& path = index.files[chunk.file].path;
        const auto name = std::string_view(path).substr(path.rfind('/') + 1);
        if (options.json) {
            if (i > 0) results += ',';
            results += Object()
                           .count("rank", i + 1)
                           .text("path", path)
                           .text("name", name)
                           .decimal("score", hits[i].score)
                           .count("line", chunk.line)
                           .text("excerpt", excerpt(chunk.text))
                           .done();
        } else {
            std::cout << i + 1 << ". " << path << ':' << chunk.line << "  (" << fixed(hits[i].score, 4) << ")\n   "
                      << excerpt(chunk.text) << '\n';
        }
    }
    if (options.json) {
        const auto timing = Object()
                                .decimal("load", load_ms)
                                .decimal("embed", embed_ms)
                                .decimal("service", service_ms)
                                .decimal("similarity", similarity_ms)
                                .decimal("ranking", ranking_ms)
                                .decimal("total", total_ms)
                                .done();
        std::cout << Object()
                         .text("implementation", implementation)
                         .text("query", *options.query)
                         .raw("results", '[' + results + ']')
                         .raw("timing_ms", timing)
                         .done()
                  << '\n';
    } else if (hits.empty()) {
        std::cout << "No results\n";
    }
}

void run_status(const Options& options) {
    const auto path = to_path(options.index);
    std::error_code error;
    const bool exists = std::filesystem::exists(path, error);
    const Index index = exists ? Index::load(path) : Index{};
    const std::uint64_t bytes = exists ? std::filesystem::file_size(path, error) : 0;
    const bool service = service_healthy();
    if (options.json) {
        std::cout << Object()
                         .text("implementation", implementation)
                         .text("index", options.index)
                         .flag("index_exists", exists)
                         .count("index_bytes", bytes)
                         .text("model", index.model)
                         .count("dimensions", index.dimensions)
                         .count("files", index.files.size())
                         .count("chunks", index.chunks.size())
                         .flag("service_ok", service)
                         .done()
                  << '\n';
        return;
    }
    if (exists) {
        std::cout << "Index: " << options.index << " (" << index.files.size() << " files, " << index.chunks.size()
                  << " chunks, " << bytes << " bytes)\nModel: " << index.model << " (" << index.dimensions
                  << " dimensions)\n";
    } else {
        std::cout << "Index: " << options.index << " (not created yet)\n";
    }
    std::cout << "Embedding service: " << (service ? "ok" : "unavailable") << '\n';
}

// Nearest-rank percentile of sorted, non-empty values.
double percentile(const std::vector<double>& sorted, std::size_t percent) {
    return sorted[(sorted.size() * percent + 99) / 100 - 1];
}

void run_benchmark(const Options& options) {
    auto start = Clock::now();
    const Index index = Index::load(to_path(options.index));
    const double load_ms = ms_since(start);
    if (index.chunks.empty()) throw Error("the index is empty");

    std::vector<double> similarity_times, ranking_times;
    double checksum = 0;
    for (std::size_t i = 0; i < options.iterations; ++i) {
        start = Clock::now();
        const auto scores = similarity(index, index.vector(i % index.chunks.size()));
        similarity_times.push_back(ms_since(start));
        start = Clock::now();
        const auto hits = rank(index, scores, options.top_k);
        ranking_times.push_back(ms_since(start));
        checksum += hits[0].score;
    }
    std::ranges::sort(similarity_times);
    std::ranges::sort(ranking_times);
    const double s50 = percentile(similarity_times, 50), s95 = percentile(similarity_times, 95);
    const double r50 = percentile(ranking_times, 50), r95 = percentile(ranking_times, 95);
    if (options.json) {
        std::cout << Object()
                         .text("implementation", implementation)
                         .count("iterations", options.iterations)
                         .count("files", index.files.size())
                         .count("chunks", index.chunks.size())
                         .count("dimensions", index.dimensions)
                         .decimal("load_ms", load_ms)
                         .raw("similarity_ms", Object().decimal("p50", s50).decimal("p95", s95).done())
                         .raw("ranking_ms", Object().decimal("p50", r50).decimal("p95", r95).done())
                         .decimal("checksum", checksum)
                         .done()
                  << '\n';
    } else {
        std::cout << options.iterations << " searches over " << index.chunks.size() << " chunks in "
                  << index.files.size() << " files\nLoad:       " << fixed(load_ms, 3) << " ms\nSimilarity: "
                  << fixed(s50, 3) << " ms p50, " << fixed(s95, 3) << " ms p95\nRanking:    " << fixed(r50, 3)
                  << " ms p50, " << fixed(r95, 3) << " ms p95\n";
    }
}

int run(const std::vector<std::string>& args) {
    try {
        const Options options = parse_options(args);
        const std::string& command = args[0];
        if (command == "index") {
            run_index(options);
        } else if (command == "search") {
            run_search(options);
        } else if (command == "status") {
            run_status(options);
        } else {
            run_benchmark(options);
        }
        return 0;
    } catch (const UsageError& error) {
        std::cerr << "seek: " << error.what() << '\n' << usage << '\n';
        return 2;
    } catch (const std::exception& error) {
        std::cerr << "seek: " << error.what() << '\n';
        return 1;
    }
}

}  // namespace

#ifdef _WIN32
int wmain(int argc, wchar_t** argv) {
    // Emit UTF-8 with plain \n, like the other implementations.
    SetConsoleOutputCP(CP_UTF8);
    _setmode(_fileno(stdout), _O_BINARY);
    std::vector<std::string> args;
    for (int i = 1; i < argc; ++i) {
        const int size = WideCharToMultiByte(CP_UTF8, 0, argv[i], -1, nullptr, 0, nullptr, nullptr);
        std::string arg(static_cast<std::size_t>(size), '\0');
        WideCharToMultiByte(CP_UTF8, 0, argv[i], -1, arg.data(), size, nullptr, nullptr);
        arg.pop_back();
        args.push_back(std::move(arg));
    }
    return run(args);
}
#else
int main(int argc, char** argv) {
    return run({argv + 1, argv + argc});
}
#endif
