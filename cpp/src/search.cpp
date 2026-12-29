// Scoring and ranking.
#include "seek.h"

#include <algorithm>
#include <cmath>

namespace {

constexpr std::size_t excerpt_bytes = 200;

// Dot product in 8 lanes, so that it can be vectorised without changing the result.
float dot(std::span<const float> a, std::span<const float> b) {
    float lanes[8] = {};
    const float* x = a.data();
    const float* y = b.data();
    const std::size_t size = a.size();
    const std::size_t whole = size - size % 8;
    for (std::size_t i = 0; i < whole; i += 8) {
        for (std::size_t lane = 0; lane < 8; ++lane) lanes[lane] += x[i + lane] * y[i + lane];
    }
    for (std::size_t i = whole; i < size; ++i) lanes[i - whole] += x[i] * y[i];
    float sum = 0;
    for (const float lane : lanes) sum += lane;
    return sum;
}

}  // namespace

// The cosine similarity of every chunk to the query.
std::vector<float> similarity(const Index& index, std::span<const float> query) {
    const float query_norm = std::sqrt(dot(query, query));
    std::vector<float> scores;
    scores.reserve(index.chunks.size());
    for (std::size_t i = 0; i < index.chunks.size(); ++i) {
        const auto vector = index.vector(i);
        const float norms = query_norm * std::sqrt(dot(vector, vector));
        scores.push_back(norms == 0 ? 0 : dot(query, vector) / norms);
    }
    return scores;
}

// The best chunk of each file, best file first.
std::vector<Hit> rank(const Index& index, std::span<const float> scores, std::size_t top_k) {
    std::vector<std::optional<Hit>> best(index.files.size());
    for (std::size_t i = 0; i < scores.size(); ++i) {
        auto& slot = best[index.chunks[i].file];
        if (!slot || scores[i] > slot->score) slot = Hit{i, scores[i]};
    }
    std::vector<Hit> hits;
    hits.reserve(best.size());
    for (const auto& hit : best) {
        if (hit) hits.push_back(*hit);
    }
    const auto path = [&](const Hit& hit) -> const std::string& { return index.files[index.chunks[hit.chunk].file].path; };
    std::ranges::sort(hits, [&](const Hit& a, const Hit& b) {
        return a.score != b.score ? a.score > b.score : path(a) < path(b);
    });
    if (hits.size() > top_k) hits.resize(top_k);
    return hits;
}

std::string excerpt(std::string_view text) {
    std::string out;
    bool in_space = false;
    for (const char c : text) {
        if (!is_space(c)) {
            out += c;
        } else if (!in_space) {
            out += ' ';
        }
        in_space = is_space(c);
        if (out.size() > excerpt_bytes) break;
    }
    return std::string(prefix(out, excerpt_bytes));
}
