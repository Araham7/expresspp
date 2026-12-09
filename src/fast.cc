#include "express/fast.hpp"

#include <trantor/utils/Logger.h>

#include <cstdlib>
#include <cstring>

#include "express/app.hpp"

namespace express {

namespace {

const char *reason(int code) {
    switch (code) {
        case 200: return "OK";
        case 201: return "Created";
        case 204: return "";
        case 400: return "Bad Request";
        case 401: return "Unauthorized";
        case 403: return "Forbidden";
        case 404: return "Not Found";
        case 409: return "Conflict";
        case 422: return "Unprocessable Entity";
        case 429: return "Too Many Requests";
        case 500: return "Internal Server Error";
        case 503: return "Service Unavailable";
        default: return "";
    }
}

bool production() {
    for (const char *k : {"EXPRESS_ENV", "NODE_ENV"})
        if (const char *v = std::getenv(k); v && std::strcmp(v, "production") == 0) return true;
    return false;
}

}  // namespace

struct FastRes::State {
    Callback cb;
    trantor::EventLoop *loop = nullptr;
    int status = 200;
    drogon::ContentType ctype = drogon::CT_NONE;
    std::string ctypeString;
    std::vector<std::pair<std::string, std::string>> headers;
    bool sent = false;

    void deliver(const drogon::HttpResponsePtr &r) {
        if (sent) {
            LOG_WARN << "Express++: fast route sent twice, ignoring the second response";
            return;
        }
        sent = true;
        for (auto &[k, v] : headers) r->addHeader(k, v);
        if (loop && !loop->isInLoopThread())
            loop->queueInLoop([cb = std::move(cb), r] { cb(r); });
        else
            cb(r);
    }

    ~State() {
        if (!sent && cb) {  // the handler forgot to answer: never leave the client hanging
            LOG_ERROR << "Express++: fast route finished without sending a response";
            auto r = drogon::HttpResponse::newHttpResponse();
            r->setStatusCode(drogon::k500InternalServerError);
            r->setContentTypeCode(drogon::CT_APPLICATION_JSON);
            r->setBody(R"({"error":"No response"})");
            deliver(r);
        }
    }
};

FastRes::FastRes(Callback cb, trantor::EventLoop *loop) : s_(std::make_shared<State>()) {
    s_->cb = std::move(cb);
    s_->loop = loop;
}

FastRes &FastRes::status(int code) {
    s_->status = code;
    return *this;
}

FastRes &FastRes::set(const std::string &name, const std::string &value) {
    if (strcasecmp(name.c_str(), "content-type") == 0) return type(value);
    s_->headers.emplace_back(name, value);
    return *this;
}

FastRes &FastRes::type(const std::string &t) {
    s_->ctypeString.clear();
    if (t == "json" || t == "application/json") s_->ctype = drogon::CT_APPLICATION_JSON;
    else if (t == "text" || t == "text/plain") s_->ctype = drogon::CT_TEXT_PLAIN;
    else if (t == "html" || t == "text/html") s_->ctype = drogon::CT_TEXT_HTML;
    else {
        s_->ctype = drogon::CT_CUSTOM;
        s_->ctypeString = t;
    }
    return *this;
}

int FastRes::statusCode() const { return s_->status; }
bool FastRes::sent() const { return s_->sent; }

static drogon::HttpResponsePtr build(FastRes::State &s, std::string body, drogon::ContentType fallback) {
    auto r = drogon::HttpResponse::newHttpResponse();
    r->setStatusCode(static_cast<drogon::HttpStatusCode>(s.status));
    if (s.ctype == drogon::CT_CUSTOM)
        r->setContentTypeString(s.ctypeString);
    else
        r->setContentTypeCode(s.ctype == drogon::CT_NONE ? fallback : s.ctype);
    r->setBody(std::move(body));
    return r;
}

void FastRes::json(const Json &v) { s_->deliver(build(*s_, stringify(v), drogon::CT_APPLICATION_JSON)); }

void FastRes::send(std::string body) { s_->deliver(build(*s_, std::move(body), drogon::CT_TEXT_HTML)); }

void FastRes::sendStatus(int code) {
    s_->status = code;
    s_->deliver(build(*s_, code == 204 || code == 304 ? "" : reason(code), drogon::CT_TEXT_PLAIN));
}

void FastRes::sendRaw(const drogon::HttpResponsePtr &resp) { s_->deliver(resp); }

void FastRes::fail(std::exception_ptr err) {
    if (s_->sent) {
        try {
            std::rethrow_exception(err);
        } catch (const std::exception &e) {
            LOG_ERROR << "Express++: fast route error after the response was sent: " << e.what();
        } catch (...) {
        }
        return;
    }
    int status = 500;
    std::string message = "Internal Server Error";
    Json extra;
    std::vector<std::pair<std::string, std::string>> hdrs;
    try {
        std::rethrow_exception(err);
    } catch (const HttpError &e) {
        status = e.status();
        message = e.what();
        extra = e.extra();
        hdrs = e.headers();
    } catch (const std::exception &e) {
        LOG_ERROR << "Express++: fast route: " << e.what();
        if (!production()) message = e.what();
    } catch (...) {
    }
    Json body = obj("error", message);
    if (extra.isObject())
        for (const auto &k : extra.getMemberNames()) body[k] = extra[k];
    for (auto &h : hdrs) s_->headers.push_back(h);
    s_->status = status;
    s_->ctype = drogon::CT_APPLICATION_JSON;
    s_->ctypeString.clear();
    s_->deliver(build(*s_, stringify(body), drogon::CT_APPLICATION_JSON));
}

}  // namespace express
