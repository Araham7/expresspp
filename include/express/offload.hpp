#pragma once
/* express::offload(fn): run slow, blocking work (password hashing, image resizing, a blocking library call)
   on Express++'s worker pool and co_await the result. The IO loop keeps serving other requests meanwhile,
   and the coroutine continues on the same IO loop it started on.

     app.post("/x", [](express::Req req, express::Res res) -> express::Task<> {
         std::string out = co_await express::offload([] { return slowThing(); });
         res.send(out);
     });

   Outside a coroutine: express::offload(fn).get() runs it right here.

   Named pools (0.6.0): heavy jobs of one kind can get their own threads, so they never make the
   other kinds wait in the same line. A pool is made the first time its name is used and lives
   until the program ends.

     express::Pool &video = express::pool("video", 2);        // 2 threads (env EXPRESS_POOL_VIDEO_THREADS wins)
     auto out = co_await express::offload(video, [] { return transcode(); });
     auto row = co_await express::offload("db", [] { return readRow(); });   // by name

   Sizes: EXPRESS_POOL_THREADS sets the default pool, EXPRESS_POOL_<NAME>_THREADS a named one.
   Without them: the threads given in code, else max(2, CPU cores), as before.                    */

#include <trantor/net/EventLoop.h>

#include <coroutine>
#include <cstddef>
#include <cstdint>
#include <exception>
#include <functional>
#include <memory>
#include <optional>
#include <string>
#include <string_view>
#include <type_traits>
#include <utility>
#include <vector>

namespace express {

/* What a pool is doing right now (for /health pages, logs, tests). */
struct PoolStats {
    std::string name;
    unsigned threads = 0;      // threads the pool is set to run with
    std::size_t queued = 0;    // jobs waiting for a free thread
    std::size_t running = 0;   // jobs running now
    std::uint64_t done = 0;    // jobs finished since start (also the ones that threw)
};

/* A group of worker threads with one queue. Get one with express::pool(); it lives until the program ends. */
class Pool {
  public:
    Pool(std::string name, unsigned threads);
    ~Pool();  // runs what is still queued, then joins the threads (at program exit)
    Pool(const Pool &) = delete;
    Pool &operator=(const Pool &) = delete;

    const std::string &name() const;
    unsigned threads() const;
    /* Change the number of threads (1..1024) while running. Growing starts threads now; shrinking lets
       extra threads finish their current job and stop. Throws std::invalid_argument for 0 or > 1024. */
    void setThreads(unsigned n);
    PoolStats stats() const;
    /* Queue a job (low level; express::offload(pool, fn) is the usual way). The job must not throw. */
    void post(std::function<void()> job);

  private:
    struct Impl;
    std::unique_ptr<Impl> impl_;
};

/* The default pool: the one express::offload(fn) and hash::makeAsync/verifyAsync use. */
Pool &pool();
/* A named pool, made on first use. Names: 1-32 characters of a-z A-Z 0-9 _ -; "default" is the default pool.
   threads is only used when the pool is made: env EXPRESS_POOL_<NAME>_THREADS > threads > max(2, cores).
   Later calls return the same pool and ignore threads (use setThreads to change it).
   Throws std::invalid_argument for a bad name, or a bad env value when the pool is made. */
Pool &pool(std::string_view name, unsigned threads = 0);
/* Stats of every pool made so far, default pool first, then by name. */
std::vector<PoolStats> poolStats();

namespace detail {
void runOnPool(std::function<void()> job);              // the default pool (max(2, cores) threads)
void runOnPool(Pool &pool, std::function<void()> job);  // a chosen pool
}  // namespace detail

template <class T>
class [[nodiscard]] Offload {
  public:
    explicit Offload(std::function<T()> fn, Pool *pool = nullptr) : fn_(std::move(fn)), pool_(pool) {}
    bool await_ready() const noexcept { return false; }
    void await_suspend(std::coroutine_handle<> h) {
        trantor::EventLoop *loop = trantor::EventLoop::getEventLoopOfCurrentThread();
        std::function<void()> job = [this, h, loop] {
            try {
                if constexpr (std::is_void_v<T>)
                    fn_();
                else
                    value_.emplace(fn_());
            } catch (...) {
                err_ = std::current_exception();
            }
            if (loop)
                loop->queueInLoop([h] { h.resume(); });
            else
                h.resume();
        };
        if (pool_)
            detail::runOnPool(*pool_, std::move(job));
        else
            detail::runOnPool(std::move(job));
    }
    T await_resume() {
        if (err_) std::rethrow_exception(err_);
        if constexpr (!std::is_void_v<T>) return std::move(*value_);
    }
    T get() { return fn_(); }

  private:
    std::function<T()> fn_;
    Pool *pool_ = nullptr;
    std::conditional_t<std::is_void_v<T>, char, std::optional<T>> value_{};
    std::exception_ptr err_;
};

template <class F>
auto offload(F &&fn) {
    using T = std::invoke_result_t<F &>;
    return Offload<T>(std::function<T()>(std::forward<F>(fn)));
}

/* Run fn on a chosen pool: co_await express::offload(express::pool("video"), fn) */
template <class F>
auto offload(Pool &pool, F &&fn) {
    using T = std::invoke_result_t<F &>;
    return Offload<T>(std::function<T()>(std::forward<F>(fn)), &pool);
}

/* Same, by name: co_await express::offload("video", fn). The pool is made on first use. */
template <class F>
auto offload(std::string_view name, F &&fn) {
    return offload(pool(name), std::forward<F>(fn));
}

}  // namespace express
