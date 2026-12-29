#pragma once
#include <condition_variable>
#include <functional>
#include <mutex>
#include <queue>
#include <thread>
#include <vector>

// Runs submitted jobs on a fixed number of background threads.
class ThreadPool {
public:
    explicit ThreadPool(unsigned count);
    ~ThreadPool();
    void submit(std::function<void()> job);

private:
    void work();
    std::mutex mutex_;
    std::condition_variable ready_;
    std::queue<std::function<void()>> jobs_;
    std::vector<std::thread> workers_;
    bool stopping_ = false;
};
