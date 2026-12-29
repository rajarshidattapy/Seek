// The small part of JSON that Seek needs.
#include "seek.h"

#include <charconv>

namespace {

constexpr int max_depth = 64;

class Parser {
public:
    explicit Parser(std::string_view text) : text_(text) {}

    Json document() {
        Json result = value(0);
        space();
        if (at_ != text_.size()) fail();
        return result;
    }

private:
    [[noreturn]] void fail() const { throw Error("invalid JSON at byte " + std::to_string(at_)); }

    char peek() const { return at_ < text_.size() ? text_[at_] : '\0'; }

    void space() {
        while (peek() == ' ' || peek() == '\n' || peek() == '\r' || peek() == '\t') ++at_;
    }

    void expect(std::string_view token) {
        if (!text_.substr(at_).starts_with(token)) fail();
        at_ += token.size();
    }

    bool accept(char c) {
        if (peek() != c) return false;
        ++at_;
        return true;
    }

    Json value(int depth) {
        if (depth > max_depth) fail();
        space();
        switch (peek()) {
        case '{': return {object(depth)};
        case '[': return {array(depth)};
        case '"': return {string()};
        case 't': expect("true"); return {true};
        case 'f': expect("false"); return {false};
        case 'n': expect("null"); return {nullptr};
        default: return {number()};
        }
    }

    double number() {
        double result = 0;
        const auto [end, error] = std::from_chars(text_.data() + at_, text_.data() + text_.size(), result);
        if (error != std::errc()) fail();
        at_ = static_cast<std::size_t>(end - text_.data());
        return result;
    }

    Json::Array array(int depth) {
        Json::Array items;
        ++at_;
        space();
        if (accept(']')) return items;
        while (true) {
            items.push_back(value(depth + 1));
            space();
            if (accept(']')) return items;
            expect(",");
        }
    }

    Json::Object object(int depth) {
        Json::Object fields;
        ++at_;
        space();
        if (accept('}')) return fields;
        while (true) {
            space();
            std::string key = string();
            space();
            expect(":");
            fields.emplace_back(std::move(key), value(depth + 1));
            space();
            if (accept('}')) return fields;
            expect(",");
        }
    }

    std::string string() {
        expect("\"");
        std::string out;
        while (true) {
            const auto end = text_.find_first_of("\"\\", at_);
            if (end == std::string_view::npos) fail();
            out += text_.substr(at_, end - at_);
            at_ = end + 1;
            if (text_[end] == '"') return out;
            escape(out);
        }
    }

    void escape(std::string& out) {
        const char c = peek();
        ++at_;
        switch (c) {
        case '"':
        case '\\':
        case '/': out += c; break;
        case 'b': out += '\b'; break;
        case 'f': out += '\f'; break;
        case 'n': out += '\n'; break;
        case 'r': out += '\r'; break;
        case 't': out += '\t'; break;
        case 'u': {
            std::uint32_t code = hex4();
            if (code >= 0xd800 && code < 0xdc00) {
                expect("\\u");
                const std::uint32_t low = hex4();
                if (low < 0xdc00 || low >= 0xe000) fail();
                code = 0x10000 + ((code - 0xd800) << 10) + (low - 0xdc00);
            } else if (code >= 0xdc00 && code < 0xe000) {
                fail();
            }
            append_utf8(out, code);
            break;
        }
        default: fail();
        }
    }

    std::uint32_t hex4() {
        std::uint32_t code = 0;
        if (text_.size() - at_ < 4) fail();
        const char* begin = text_.data() + at_;
        const auto [end, error] = std::from_chars(begin, begin + 4, code, 16);
        if (error != std::errc() || end != begin + 4) fail();
        at_ += 4;
        return code;
    }

    static void append_utf8(std::string& out, std::uint32_t code) {
        const auto tail = [&](int shift) { out += static_cast<char>(0x80 | ((code >> shift) & 0x3f)); };
        if (code < 0x80) {
            out += static_cast<char>(code);
        } else if (code < 0x800) {
            out += static_cast<char>(0xc0 | (code >> 6));
            tail(0);
        } else if (code < 0x10000) {
            out += static_cast<char>(0xe0 | (code >> 12));
            tail(6);
            tail(0);
        } else {
            out += static_cast<char>(0xf0 | (code >> 18));
            tail(12);
            tail(6);
            tail(0);
        }
    }

    std::string_view text_;
    std::size_t at_ = 0;
};

template <class T>
const T& get(const Json& json) {
    if (const T* value = std::get_if<T>(&json.value)) return *value;
    throw Error("unexpected response from the embedding service");
}

}  // namespace

const Json& Json::at(std::string_view key) const {
    for (const auto& [name, field] : get<Object>(*this)) {
        if (name == key) return field;
    }
    throw Error("unexpected response from the embedding service");
}

double Json::as_number() const { return get<double>(*this); }
const std::string& Json::as_string() const { return get<std::string>(*this); }
const Json::Array& Json::as_array() const { return get<Array>(*this); }

Json parse_json(std::string_view text) {
    return Parser(text).document();
}

void write_json_string(std::string& out, std::string_view text) {
    constexpr char hex[] = "0123456789abcdef";
    out += '"';
    for (const char c : text) {
        switch (c) {
        case '"': out += "\\\""; break;
        case '\\': out += "\\\\"; break;
        case '\n': out += "\\n"; break;
        case '\r': out += "\\r"; break;
        case '\t': out += "\\t"; break;
        default:
            if (const auto byte = static_cast<unsigned char>(c); byte < 0x20) {
                out += "\\u00";
                out += hex[byte >> 4];
                out += hex[byte & 15];
            } else {
                out += c;
            }
        }
    }
    out += '"';
}

std::string quote(std::string_view text) {
    std::string out;
    write_json_string(out, text);
    return out;
}
