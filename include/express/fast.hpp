#pragma once
/* Fast routes: Drogon speed for your hottest endpoints, inside a normal Express++ app.

     app.fastGet("/health", [](express::FastReq, express::FastRes res) { res.send("ok"); });
     app.fastPost("/sensors/:id", [](express::FastReq req, express::FastRes res) {
         ingest(req.param("id"), req.json());
         res.status(201).json(express::obj("ok", true));
     });
     app.fastGet("/stats", [](express::FastReq, express::FastRes res) -> express::Task<> {   // coroutine
         auto n = co_await Reading.countDocumentsAsync();
         res.json(express::obj("count", n));
     });

   A fast route is looked up first (hash table, before any middleware) and answered straight away:
     - NO middleware runs for it: no helmet, cors, logger, json(), auth, rateLimit. Do what you need
       inside the handler (or keep that endpoint a normal route).
     - paths: exact ("/health") or with :params ("/sensors/:id"). No regex, no optional params, no *.
     - errors: throw express::HttpError(400, "...") -> 400 {"error": "..."}; anything else -> 500.
     - a FastRes that is dropped without sending answers 500, so a request never hangs.
   Everything else (FastReq / FastRes) is a small subset of Req / Res with the same names.          */

#include <drogon/HttpRequest.h>
#include <drogon/HttpResponse.h>
#include <trantor/net/EventLoop.h>

#include <functional>
#include <memory>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

#include "json.hpp"

namespace express {

class FastReq {
  public:
    FastReq(drogon::HttpRequestPtr raw, std::vector<std::pair<std::string, std::string>> params)
        : raw_(std::move(raw)), params_(std::move(params)) {}

    std::string method() const { return raw_->methodString(); }
    const std::string &path() const { return raw_->path(); }
    std::string param(const std::string &name, const std::string &def = "") const {
        for (const auto &[k, v] : params_)
            if (k == name) return v;
        return def;
    }
    std::string query(const std::string &name, const std::string &def = "") const {
        const auto &all = raw_->getParameters();
        auto it = all.find(name);
        return it == all.end() ? def : it->second;
    }
    const std::string &header(const std::string &name) const { return raw_->getHeader(name); }
    std::string body() const { return std::string(raw_->body()); }
    const Json &json() const {  // null if the body is not JSON
        static const Json null;
        auto p = raw_->getJsonObject();
        return p ? *p : null;
    }
    const drogon::HttpRequestPtr &raw() const { return raw_; }

  private:
    drogon::HttpRequestPtr raw_;
    std::vector<std::pair<std::string, std::string>> params_;
};

class FastRes {
  public:
    using Callback = std::function<void(const drogon::HttpResponsePtr &)>;
    FastRes(Callback cb, trantor::EventLoop *loop);

    FastRes &status(int code);
    FastRes &set(const std::string &name, const std::string &value);
    FastRes &type(const std::string &t);  // "json" | "text" | "html" | any MIME type
    void json(const Json &v);
    void send(std::string body);           // text/html unless type() was set (like Express)
    void sendStatus(int code);
    void end() { sendStatus(statusCode()); }
    void sendRaw(const drogon::HttpResponsePtr &resp);  // your own drogon response
    int statusCode() const;
    bool sent() const;

    void fail(std::exception_ptr err);  // what an uncaught exception turns into (HttpError -> its status)
    struct State;

  private:
    std::shared_ptr<State> s_;
};

using FastHandler = std::function<void(FastReq, FastRes)>;

}  // namespace express
