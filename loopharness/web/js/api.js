/* ============================================================
   API 层 —— fetch + SSE
   SSE 用 fetch + ReadableStream 手动解析，而不是 EventSource：
   因为要用 POST 发消息体，而 EventSource 只支持 GET。
   ============================================================ */
(function (global) {
    'use strict';

    function jsonFetch(url, opts) {
        return fetch(url, opts).then(function (r) {
            if (!r.ok) {
                return r.text().then(function (t) {
                    throw new Error('HTTP ' + r.status + ' ' + t.slice(0, 200));
                });
            }
            return r.json();
        });
    }

    var API = {
        health: function () {
            return jsonFetch('/api/health');
        },

        getModel: function () {
            return jsonFetch('/api/model');
        },

        saveModel: function (cfg) {
            return jsonFetch('/api/model', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(cfg)
            });
        },

        testModel: function (cfg) {
            return jsonFetch('/api/model/test', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(cfg)
            });
        },

        listSessions: function () {
            return jsonFetch('/api/sessions');
        },

        getSession: function (id) {
            return jsonFetch('/api/sessions/' + encodeURIComponent(id));
        },

        newSession: function () {
            return jsonFetch('/api/sessions', { method: 'POST' });
        },

        delSession: function (id) {
            return jsonFetch('/api/sessions/' + encodeURIComponent(id), { method: 'DELETE' });
        },

        reset: function (sessionId) {
            return jsonFetch('/api/reset', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ sessionId: sessionId })
            });
        },

        approve: function (sessionId, callId, decision) {
            return jsonFetch('/api/approve', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ sessionId: sessionId, callId: callId, decision: decision })
            });
        },

        /**
         * 流式对话。
         * handlers: {onEvent(type, data), onDone(data), onError(err)}
         * 返回 {abort()}。
         */
        chatStream: function (payload, handlers) {
            return streamPost('/api/chat/stream', payload, handlers);
        },

        /** 学习模式：跑一个 ToyAgent 场景（事件格式与 chatStream 一致）。 */
        learnStream: function (payload, handlers) {
            return streamPost('/api/learn/chat/stream', payload, handlers);
        },

        learnScenarios: function () {
            return jsonFetch('/api/learn/scenarios');
        },

        learnArticle: function (stepId) {
            return jsonFetch('/api/learn/article/' + encodeURIComponent(stepId));
        },

        learnReset: function (stepId) {
            return jsonFetch('/api/learn/reset/' + encodeURIComponent(stepId), { method: 'POST' });
        }
    };

    /** SSE POST 的共用实现（EventSource 不支持 POST，只能手解析流）。 */
    function streamPost(url, payload, handlers) {
        var ctrl = new AbortController();

        fetch(url, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload),
            signal: ctrl.signal
        }).then(function (resp) {
            if (!resp.ok) throw new Error('HTTP ' + resp.status);
            var reader = resp.body.getReader();
            var decoder = new TextDecoder('utf-8');
            var buf = '';

            function pump() {
                return reader.read().then(function (res) {
                    if (res.done) {
                        if (handlers.onClose) handlers.onClose();
                        return;
                    }
                    buf += decoder.decode(res.value, { stream: true });

                    // SSE 以空行分隔帧
                    var idx;
                    while ((idx = buf.indexOf('\n\n')) >= 0) {
                        var frame = buf.slice(0, idx);
                        buf = buf.slice(idx + 2);
                        parseFrame(frame, handlers);
                    }
                    return pump();
                });
            }
            return pump();
        }).catch(function (err) {
            if (err.name === 'AbortError') return;
            if (handlers.onError) handlers.onError(err);
        });

        return {
            abort: function () { ctrl.abort(); }
        };
    }

    function parseFrame(frame, handlers) {
        if (!frame || frame.charAt(0) === ':') return;  // 心跳

        var type = '';
        var dataLines = [];

        frame.split('\n').forEach(function (line) {
            if (line.indexOf('event:') === 0) {
                type = line.slice(6).trim();
            } else if (line.indexOf('data:') === 0) {
                dataLines.push(line.slice(5).trim());
            }
        });

        if (!dataLines.length) return;
        var raw = dataLines.join('\n');
        var data;
        try {
            data = JSON.parse(raw);
        } catch (e) {
            return;
        }

        // 服务端的 done/error 帧走单独回调
        if (type === 'done' || data.type === 'done') {
            if (handlers.onDone) handlers.onDone(data);
            return;
        }
        if (data.type === 'error') {
            if (handlers.onError) handlers.onError(new Error(data.message || '服务端错误'));
            return;
        }
        if (handlers.onEvent) handlers.onEvent(data.type || type, data);
    }

    global.API = API;
})(window);
