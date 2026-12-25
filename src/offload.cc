#include "express/offload.hpp"

#include <trantor/utils/Logger.h>

#include <algorithm>
#include <cctype>
#include <condition_variable>
#include <cstdlib>
#include <deque>
#include <map>
#include <mutex>
#include <pthread.h>
#include <stdexcept>
#include <thread>
#include <vector>

namespace express {

namespace {

constexpr unsigned kMaxThreads = 1024;

unsigned defaultThreads() { return std::max(2u, std::thread::hardware_concurrency()); }

// "video-jobs" -> "EXPRESS_POOL_VIDEO_JOBS_THREADS"; the default pool -> "EXPRESS_POOL_THREADS"
std::string envName(const std::string &pool) {
    if (pool == "default") return "EXPRESS_POOL_THREADS";
    std::string out = "EXPRESS_POOL_";
    for (char c : pool) out += c == '-' ? '_' : static_cast<char>(std::toupper(static_cast<unsigned char>(c)));
    return out + "_THREADS";
}

// threads from the environment, or 0 when unset. A bad value is logged and ignored (never throws:
// the default pool may be made inside a request).
unsigned envThreads(const std::string &pool) {
    std::string key = envName(pool);
    const char *v = std::getenv(key.c_str());
    if (!v || !*v) return 0;
    char *end = nullptr;
    long n = std::strtol(v, &end, 10);
    if (*end != '\0' || n < 1 || n > static_cast<long>(kMaxThreads)) {
        LOG_ERROR << "Express++: " << key << "=\"" << v << "\" ignored (must be a whole number 1.." << kMaxThreads << ")";
        return 0;
    }
    return static_cast<unsigned>(n);
}

void checkName(std::string_view name) {
    bool ok = !name.empty() && name.size() <= 32 &&
              std::all_of(name.begin(), name.end(), [](char c) {
                  return std::isalnum(static_cast<unsigned char>(c)) || c == '_' || c == '-';
              });
    if (!ok)
        throw std::invalid_argument("express::pool: bad name \"" + std::string(name) +
                                    "\" (1-32 characters of a-z A-Z 0-9 _ -)");
}

void checkThreads(unsigned n) {
    if (n < 1 || n > kMaxThreads)
        throw std::invalid_argument("express::Pool::setThreads: threads must be 1.." + std::to_string(kMaxThreads));
}

}  // namespace

struct Pool::Impl {
    std::string name;
    mutable std::mutex m;
    std::condition_variable cv;
    std::deque<std::function<void()>> q;
    std::vector<std::thread> workers;  // includes threads that stopped after a shrink (joined at exit)
    unsigned target = 0;               // threads wanted
    unsigned alive = 0;                // threads running their loop
    std::size_t running = 0;
    std::uint64_t done = 0;
    bool stop = false;

    void spawn() {  // m held
        alive++;
        workers.emplace_back([this] { loop(); });
    }

    void loop() {
        std::string tname = ("xpp-" + name).substr(0, 15);  // Linux limit: 15 characters
        pthread_setname_np(pthread_self(), tname.c_str());
        for (;;) {
            std::function<void()> job;
            {
                std::unique_lock<std::mutex> lk(m);
                cv.wait(lk, [this] { return stop || !q.empty() || alive > target; });
                if (alive > target) {  // shrunk by setThreads: this thread leaves
                    alive--;
                    if (!q.empty()) cv.notify_one();  // the wake-up may have been meant for a job: pass it on
                    return;
                }
                if (stop && q.empty()) {
                    alive--;
                    return;
                }
                job = std::move(q.front());
                q.pop_front();
                running++;
            }
            try {
                job();
            } catch (const std::exception &e) {
                LOG_ERROR << "Express++ pool \"" << name << "\": job threw: " << e.what();
            } catch (...) {
                LOG_ERROR << "Express++ pool \"" << name << "\": job threw";
            }
            job = nullptr;  // free what the job captured before counting it as done
            {
                std::lock_guard<std::mutex> lk(m);
                running--;
                done++;
            }
        }
    }
};

Pool::Pool(std::string name, unsigned threads) : impl_(std::make_unique<Impl>()) {
    checkThreads(threads);
    impl_->name = std::move(name);
    std::lock_guard<std::mutex> lk(impl_->m);
    impl_->target = threads;
    for (unsigned i = 0; i < threads; i++) impl_->spawn();
}

Pool::~Pool() {
    {
        std::lock_guard<std::mutex> lk(impl_->m);
        impl_->stop = true;
    }
    impl_->cv.notify_all();
    for (auto &t : impl_->workers)
        if (t.joinable()) t.join();
}

const std::string &Pool::name() const { return impl_->name; }

unsigned Pool::threads() const {
    std::lock_guard<std::mutex> lk(impl_->m);
    return impl_->target;
}

void Pool::setThreads(unsigned n) {
    checkThreads(n);
    {
        std::lock_guard<std::mutex> lk(impl_->m);
        if (impl_->stop) return;
        impl_->target = n;
        while (impl_->alive < impl_->target) impl_->spawn();
    }
    impl_->cv.notify_all();  // extra threads (after a shrink) wake up and leave
}

PoolStats Pool::stats() const {
    std::lock_guard<std::mutex> lk(impl_->m);
    PoolStats s;
    s.name = impl_->name;
    s.threads = impl_->target;
    s.queued = impl_->q.size();
    s.running = impl_->running;
    s.done = impl_->done;
    return s;
}

void Pool::post(std::function<void()> job) {
    {
        std::lock_guard<std::mutex> lk(impl_->m);
        impl_->q.push_back(std::move(job));
    }
    impl_->cv.notify_one();
}

namespace {

struct Registry {
    std::mutex m;
    std::map<std::string, std::unique_ptr<Pool>, std::less<>> named;  // not the default pool
};

Registry &registry() {
    static Registry r;
    return r;
}

}  // namespace

Pool &pool() {
    // made on first use, like the 0.5 pool; EXPRESS_POOL_THREADS can change its size
    static Pool p("default", [] {
        unsigned env = envThreads("default");
        return env ? env : defaultThreads();
    }());
    return p;
}

Pool &pool(std::string_view name, unsigned threads) {
    checkName(name);
    if (name == "default") return pool();
    if (threads > kMaxThreads) checkThreads(threads);
    Registry &r = registry();
    std::lock_guard<std::mutex> lk(r.m);
    auto it = r.named.find(name);
    if (it != r.named.end()) return *it->second;
    std::string key(name);
    unsigned env = envThreads(key);
    unsigned n = env ? env : (threads ? threads : defaultThreads());
    auto made = std::make_unique<Pool>(key, n);
    Pool &ref = *made;
    r.named.emplace(std::move(key), std::move(made));
    return ref;
}

std::vector<PoolStats> poolStats() {
    std::vector<PoolStats> out;
    out.push_back(pool().stats());
    Registry &r = registry();
    std::lock_guard<std::mutex> lk(r.m);
    for (auto &[name, p] : r.named) out.push_back(p->stats());
    return out;
}

namespace detail {

void runOnPool(std::function<void()> job) { pool().post(std::move(job)); }

void runOnPool(Pool &p, std::function<void()> job) { p.post(std::move(job)); }

}  // namespace detail

}  // namespace express
