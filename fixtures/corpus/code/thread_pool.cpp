#include "thread_pool.h"

// Workers sleep on a condition variable until a job is queued or the pool stops.
void ThreadPool::work() {
    while (true) {
        std::unique_lock lock(mutex_);
        ready_.wait(lock, [this] { return stopping_ || !jobs_.empty(); });
        if (jobs_.empty()) return;
        auto job = std::move(jobs_.front());
        jobs_.pop();
        lock.unlock();
        job();
    }
}
