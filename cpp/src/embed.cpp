// Client for the shared embedding service.
#include "seek.h"

#include <algorithm>
#include <cstdlib>

#ifdef _WIN32
#define NOMINMAX
#include <winsock2.h>
#include <ws2tcpip.h>
#else
#include <netdb.h>
#include <sys/socket.h>
#include <unistd.h>
#endif

namespace {

#ifdef _WIN32
using Handle = SOCKET;
constexpr Handle no_socket = INVALID_SOCKET;
constexpr int send_flags = 0;
void close_socket(Handle handle) { closesocket(handle); }
void start_network() {
    static const int result = [] {
        WSADATA data;
        return WSAStartup(MAKEWORD(2, 2), &data);
    }();
    if (result != 0) throw Error("cannot start Winsock");
}
#else
using Handle = int;
constexpr Handle no_socket = -1;
constexpr int send_flags = MSG_NOSIGNAL;
void close_socket(Handle handle) { close(handle); }
void start_network() {}
#endif

struct Socket {
    Handle handle = no_socket;
    Socket() = default;
    Socket(const Socket&) = delete;
    Socket& operator=(const Socket&) = delete;
    ~Socket() {
        if (handle != no_socket) close_socket(handle);
    }
};

// Sends `message` and returns everything the server replies until it closes. Empty means failure.
std::string exchange(const std::string& host, const std::string& port, std::string_view message) {
    start_network();
    addrinfo hints{};
    hints.ai_family = AF_UNSPEC;
    hints.ai_socktype = SOCK_STREAM;
    addrinfo* addresses = nullptr;
    if (getaddrinfo(host.c_str(), port.c_str(), &hints, &addresses) != 0) return {};
    Socket socket;
    for (const addrinfo* a = addresses; a != nullptr; a = a->ai_next) {
        const Handle handle = ::socket(a->ai_family, a->ai_socktype, a->ai_protocol);
        if (handle == no_socket) continue;
        if (connect(handle, a->ai_addr, static_cast<socklen_t>(a->ai_addrlen)) == 0) {
            socket.handle = handle;
            break;
        }
        close_socket(handle);
    }
    freeaddrinfo(addresses);
    if (socket.handle == no_socket) return {};

    while (!message.empty()) {
        const auto size = static_cast<int>(std::min<std::size_t>(message.size(), 1 << 20));
        const auto sent = send(socket.handle, message.data(), size, send_flags);
        if (sent <= 0) return {};
        message.remove_prefix(static_cast<std::size_t>(sent));
    }
    std::string response;
    std::vector<char> buffer(1 << 16);
    while (true) {
        const auto got = recv(socket.handle, buffer.data(), static_cast<int>(buffer.size()), 0);
        if (got < 0) return {};
        if (got == 0) return response;
        response.append(buffer.data(), static_cast<std::size_t>(got));
    }
}

bool equal_ignoring_case(std::string_view a, std::string_view b) {
    const auto lower = [](char c) { return c >= 'A' && c <= 'Z' ? static_cast<char>(c + 32) : c; };
    return std::ranges::equal(a, b, {}, lower, lower);
}

std::string request(std::string_view method, std::string_view path, std::string_view body) {
    const char* variable = std::getenv("AI_SERVICE_URL");
    const std::string url = variable != nullptr ? variable : "http://127.0.0.1:8787";
    std::string_view host = url;
    if (!host.starts_with("http://")) throw Error("AI_SERVICE_URL must look like http://host:port");
    host.remove_prefix(7);
    while (host.ends_with('/')) host.remove_suffix(1);
    if (host.empty() || host.find('/') != std::string_view::npos) {
        throw Error("AI_SERVICE_URL must look like http://host:port");
    }
    const auto colon = host.rfind(':');
    const bool has_port = colon != std::string_view::npos;
    const std::string port(has_port ? host.substr(colon + 1) : "80");

    std::string message;
    message.append(method).append(" ").append(path).append(" HTTP/1.1\r\nHost: ").append(host);
    message.append("\r\nContent-Type: application/json\r\nContent-Length: ").append(std::to_string(body.size()));
    message.append("\r\nConnection: close\r\n\r\n").append(body);
    std::string response = exchange(std::string(host.substr(0, colon)), port, message);
    if (response.empty()) throw Error("cannot reach the embedding service at " + url);

    const auto split = response.find("\r\n\r\n");
    if (split == std::string::npos) throw Error("malformed service response");
    std::string_view head(response.data(), split);
    const auto space = head.find(' ');
    const auto status = space == std::string_view::npos ? std::string_view() : head.substr(space + 1, 3);
    if (status != "200") throw Error("embedding service returned status " + std::string(status));

    std::string length;  // A copy, because erasing the head below moves the bytes a view would point to.
    while (!head.empty()) {
        const auto line = head.substr(0, head.find("\r\n"));
        head.remove_prefix(std::min(head.size(), line.size() + 2));
        const auto separator = line.find(':');
        if (separator != std::string_view::npos && equal_ignoring_case(line.substr(0, separator), "content-length")) {
            length = trim(line.substr(separator + 1));
        }
    }
    response.erase(0, split + 4);
    if (length != std::to_string(response.size())) throw Error("incomplete service response");
    return response;
}

}  // namespace

Response embed(std::span<const Input> inputs) {
    std::string body = "{\"inputs\":[";
    for (const Input& input : inputs) {
        if (&input != inputs.data()) body += ',';
        body += "{\"id\":";
        write_json_string(body, input.id);
        if (input.title) {
            body += ",\"type\":\"document\",\"title\":";
            write_json_string(body, *input.title);
        } else {
            body += ",\"type\":\"query\"";
        }
        body += ",\"text\":";
        write_json_string(body, input.text);
        body += '}';
    }
    body += "]}";

    const Json reply = parse_json(request("POST", "/v1/embeddings", body));
    Response response;
    response.model = reply.at("model").as_string();
    response.dimensions = static_cast<std::size_t>(reply.at("dimensions").as_number());
    response.service_ms = reply.at("processing_ms").as_number();
    const auto& data = reply.at("data").as_array();
    if (data.size() != inputs.size() || response.dimensions == 0) {
        throw Error("unexpected response from the embedding service");
    }
    response.vectors.reserve(data.size() * response.dimensions);
    for (std::size_t i = 0; i < data.size(); ++i) {
        const auto& vector = data[i].at("embedding").as_array();
        if (data[i].at("id").as_string() != inputs[i].id || vector.size() != response.dimensions) {
            throw Error("unexpected response from the embedding service");
        }
        for (const Json& number : vector) response.vectors.push_back(static_cast<float>(number.as_number()));
    }
    return response;
}

bool service_healthy() {
    try {
        request("GET", "/health", "");
        return true;
    } catch (const Error&) {
        return false;
    }
}
