//! PlantUML Preview for OpenIDEA.
//!
//! The HTML view owns only presentation. The source text lives in OpenIDEA's
//! persistent plugin storage so idle reclaim and IDE restarts do not lose it.
//! Rendering is a stateless HTTPS GET to the declared PlantUML service: the
//! source is hex-encoded as UTF-8, which PlantUML accepts without a
//! compression dependency, and the returned SVG is passed back to the view.

use std::time::{SystemTime, UNIX_EPOCH};

use openidea_plugin::host::{self, storage};
use openidea_plugin::views::{Body, View, ViewEvent, Viewport, Views};
use openidea_plugin::{Error, HttpRequest, Invocation, LogLevel, Plugin, register_plugin};
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};

const VIEW: &str = "plantuml-preview";
const SOURCE_KEY: &str = "source.v1";
const PAGE: &str = include_str!("page.html");
const RENDER_URL: &str = "https://www.plantuml.com/plantuml/svg/~h";
const SHARE_URL: &str = "https://www.plantuml.com/plantuml/uml/~h";
const MAX_SOURCE_BYTES: usize = 32 * 1024;
const MAX_SVG_BYTES: usize = 2 * 1024 * 1024;
const FETCH_TIMEOUT_MS: u32 = 12_000;

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
struct SavedSource {
    text: String,
    updated_at: u64,
}

fn now_secs() -> u64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|value| value.as_secs())
        .unwrap_or(0)
}

/// Encode UTF-8 bytes as lowercase hex, the form PlantUML accepts after `~h`.
fn hex_encode(input: &str) -> String {
    const DIGITS: &[u8; 16] = b"0123456789abcdef";
    let mut encoded = String::with_capacity(input.len() * 2);
    for byte in input.as_bytes() {
        encoded.push(DIGITS[(byte >> 4) as usize] as char);
        encoded.push(DIGITS[(byte & 0x0f) as usize] as char);
    }
    encoded
}

fn load_source() -> Result<String, Error> {
    let Some(raw) = storage::get(SOURCE_KEY)? else {
        return Ok(String::new());
    };
    // Current records are JSON; fall back to a plain string so data written
    // by an earlier build is still readable.
    match serde_json::from_str::<SavedSource>(&raw) {
        Ok(record) => Ok(record.text),
        Err(_) => Ok(raw),
    }
}

fn save_source(text: &str) -> Result<(), Error> {
    let record = SavedSource {
        text: text.to_owned(),
        updated_at: now_secs(),
    };
    storage::set(
        SOURCE_KEY,
        &serde_json::to_string(&record).map_err(|e| Error::Failed(e.to_string()))?,
    )
}

fn post(message: &Value) -> Result<(), Error> {
    host::post_view_message(VIEW, &message.to_string())
}

fn post_state(source: &str, svg: Option<&str>, share_url: Option<&str>) -> Result<(), Error> {
    post(&json!({ "op": "state", "source": source, "svg": svg, "shareUrl": share_url }))
}

fn post_error(message: &str) {
    let _ = post(&json!({ "op": "error", "error": message }));
}

fn operation_log(message: &str) {
    host::log(LogLevel::Info, &format!("plantuml-preview {message}"));
}

fn validate_source(source: &str) -> Result<(), Error> {
    if source.trim().is_empty() {
        return Err(Error::Failed("源码不能为空 / Source is empty".into()));
    }
    if source.len() > MAX_SOURCE_BYTES {
        return Err(Error::Failed(format!(
            "源码超过 {MAX_SOURCE_BYTES} 字节限制 / Source exceeds {MAX_SOURCE_BYTES} bytes"
        )));
    }
    Ok(())
}

/// Render through the declared service and return the SVG body.
fn render_svg(source: &str) -> Result<String, Error> {
    validate_source(source)?;
    let encoded = hex_encode(source);
    let mut request = HttpRequest::get(&format!("{RENDER_URL}{encoded}"));
    request.timeout_ms = Some(FETCH_TIMEOUT_MS);
    let response = host::fetch(&request)?;
    if response.status != 200 {
        return Err(Error::Failed(format!(
            "渲染服务返回 HTTP {} / Render service returned HTTP {}",
            response.status, response.status
        )));
    }
    if response.body.is_empty() {
        return Err(Error::Failed(
            "渲染服务返回空内容 / Empty render response".into(),
        ));
    }
    if response.body.len() > MAX_SVG_BYTES {
        return Err(Error::Failed(
            "渲染结果超过大小限制 / Rendered SVG is too large".into(),
        ));
    }
    let svg = String::from_utf8(response.body)
        .map_err(|_| Error::Failed("渲染结果不是文本 / Render response is not UTF-8".into()))?;
    if !svg.contains("<svg") {
        return Err(Error::Failed(
            "渲染结果不是 SVG / Render response is not SVG".into(),
        ));
    }
    Ok(svg)
}

fn share_url(source: &str) -> String {
    format!("{SHARE_URL}{}", hex_encode(source))
}

impl PlantUmlPreview {
    fn handle_message(&mut self, text: &str) -> Result<(), Error> {
        let value: Value = serde_json::from_str(text)
            .map_err(|_| Error::Invalid("页面消息格式不正确 / Invalid view message".into()))?;
        let op = value.get("op").and_then(Value::as_str).unwrap_or("");
        match op {
            "init" => {
                let source = load_source()?;
                post_state(&source, None, None)
            }
            "save" => {
                let source = value.get("source").and_then(Value::as_str).unwrap_or("");
                if source.len() > MAX_SOURCE_BYTES {
                    return Err(Error::Failed(format!(
                        "源码超过 {MAX_SOURCE_BYTES} 字节限制 / Source exceeds {MAX_SOURCE_BYTES} bytes"
                    )));
                }
                save_source(source)?;
                post(&json!({ "op": "saved" }))
            }
            "render" => {
                let source = value.get("source").and_then(Value::as_str).unwrap_or("");
                let svg = render_svg(source)?;
                // Persist only on a successful render so a failed call never
                // replaces the last source the user actually rendered.
                save_source(source)?;
                post(&json!({ "op": "rendered", "svg": svg, "shareUrl": share_url(source) }))
            }
            "copy" => {
                let text = value.get("text").and_then(Value::as_str).unwrap_or("");
                if text.is_empty() {
                    return Err(Error::Invalid("没有可复制的内容 / Nothing to copy".into()));
                }
                if text.len() > MAX_SVG_BYTES {
                    return Err(Error::Failed(format!(
                        "内容超过 {MAX_SVG_BYTES} 字节限制 / Content exceeds {MAX_SVG_BYTES} bytes"
                    )));
                }
                // Go through the host instead of navigator.clipboard: the web
                // view's permissions policy blocks the Clipboard API, while the
                // host API works under the declared `clipboard` capability.
                host::copy_to_clipboard(text)?;
                post(&json!({ "op": "copied" }))
            }
            _ => Err(Error::Invalid(format!(
                "未知操作 / Unknown operation: {op}"
            ))),
        }
    }
}

#[derive(Default)]
struct PlantUmlPreview;

impl Plugin for PlantUmlPreview {
    fn run_command(
        &mut self,
        id: &str,
        _ctx: &Invocation,
        _arg: Option<&str>,
    ) -> Result<Option<String>, Error> {
        match id {
            "open" => {
                host::reveal_view(VIEW)?;
                let source = load_source()?;
                post_state(&source, None, None)?;
                Ok(None)
            }
            "render" => {
                host::reveal_view(VIEW)?;
                let source = load_source()?;
                let svg = render_svg(&source)?;
                post(&json!({ "op": "rendered", "svg": svg, "shareUrl": share_url(&source) }))?;
                Ok(None)
            }
            _ => Err(Error::NotFound(format!("command {id}"))),
        }
    }
}

impl Views for PlantUmlPreview {
    fn render(
        &mut self,
        view: &str,
        _viewport: Option<Viewport>,
        _ctx: &Invocation,
    ) -> Result<View, Error> {
        if view != VIEW {
            return Err(Error::NotFound(view.into()));
        }
        Ok(View::new(Body::Html(PAGE.into())))
    }

    fn handle(&mut self, view: &str, event: ViewEvent, _ctx: &Invocation) -> Result<(), Error> {
        if view != VIEW {
            return Err(Error::NotFound(view.into()));
        }
        if let ViewEvent::Message(text) = event {
            let value: Value = serde_json::from_str(&text)
                .ok()
                .unwrap_or_else(|| json!({}));
            let op = value
                .get("op")
                .and_then(Value::as_str)
                .unwrap_or("invalid_json");
            operation_log(&format!("request op={op}"));
            if let Err(error) = self.handle_message(&text) {
                // Error names only: never echo source text back into the view.
                post_error(&error.to_string());
            }
        }
        Ok(())
    }
}

register_plugin!(PlantUmlPreview, views);

#[cfg(test)]
mod tests {
    use super::*;
    use openidea_plugin::HttpResponse;
    use openidea_plugin::mock::MockHost;

    fn svg_sample() -> &'static str {
        "<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"100\" height=\"40\"><text>ok</text></svg>"
    }

    #[test]
    fn hex_encode_handles_ascii_and_utf8() {
        assert_eq!(hex_encode("ABC"), "414243");
        assert_eq!(hex_encode("你好"), "e4bda0e5a5bd");
    }

    #[test]
    fn render_url_uses_declared_plantuml_host() {
        let encoded = hex_encode("Alice -> Bob");
        assert!(RENDER_URL.starts_with("https://www.plantuml.com/"));
        assert_eq!(
            format!("{RENDER_URL}{encoded}"),
            format!("https://www.plantuml.com/plantuml/svg/~h{encoded}")
        );
    }

    #[test]
    fn empty_source_is_rejected_before_fetch() {
        let host = MockHost::install().with_capabilities(&["storage", "net:www.plantuml.com"]);
        host.on_fetch(|_| panic!("must not fetch for empty source"));
        let mut plugin = PlantUmlPreview;
        let message = json!({ "op": "render", "source": "   " });
        plugin
            .handle(
                VIEW,
                ViewEvent::Message(message.to_string()),
                &host.invocation(),
            )
            .unwrap();
        let reply: Value = serde_json::from_str(&host.view_messages().pop().unwrap().1).unwrap();
        assert_eq!(reply["op"], "error");
        assert!(reply["error"].as_str().unwrap().contains("empty"));
    }

    #[test]
    fn oversized_source_is_rejected_before_fetch() {
        let host = MockHost::install().with_capabilities(&["storage", "net:www.plantuml.com"]);
        host.on_fetch(|_| panic!("must not fetch for oversized source"));
        let mut plugin = PlantUmlPreview;
        let message = json!({ "op": "render", "source": "x".repeat(MAX_SOURCE_BYTES + 1) });
        plugin
            .handle(
                VIEW,
                ViewEvent::Message(message.to_string()),
                &host.invocation(),
            )
            .unwrap();
        let reply: Value = serde_json::from_str(&host.view_messages().pop().unwrap().1).unwrap();
        assert_eq!(reply["op"], "error");
    }

    #[test]
    fn render_fetches_svg_and_posts_to_view() {
        let host = MockHost::install().with_capabilities(&["storage", "net:www.plantuml.com"]);
        host.on_fetch(|request| {
            assert_eq!(request.url, format!("{RENDER_URL}416c696365202d3e20426f62"));
            Ok(HttpResponse {
                status: 200,
                headers: vec![],
                body: svg_sample().as_bytes().to_vec(),
            })
        });
        let mut plugin = PlantUmlPreview;
        let message = json!({ "op": "render", "source": "Alice -> Bob" });
        plugin
            .handle(
                VIEW,
                ViewEvent::Message(message.to_string()),
                &host.invocation(),
            )
            .unwrap();
        let reply: Value = serde_json::from_str(&host.view_messages().pop().unwrap().1).unwrap();
        assert_eq!(reply["op"], "rendered");
        assert_eq!(reply["svg"], svg_sample());
        assert!(reply["shareUrl"].as_str().unwrap().starts_with(SHARE_URL));
        assert_eq!(load_source().unwrap(), "Alice -> Bob");
    }

    #[test]
    fn http_failure_is_reported_without_echoing_source() {
        let host = MockHost::install().with_capabilities(&["storage", "net:www.plantuml.com"]);
        host.on_fetch(|_| {
            Ok(HttpResponse {
                status: 503,
                headers: vec![],
                body: vec![],
            })
        });
        let mut plugin = PlantUmlPreview;
        let message = json!({ "op": "render", "source": "Alice -> Bob: secret" });
        plugin
            .handle(
                VIEW,
                ViewEvent::Message(message.to_string()),
                &host.invocation(),
            )
            .unwrap();
        let raw = host.view_messages().pop().unwrap().1;
        assert!(!raw.contains("secret"));
        let reply: Value = serde_json::from_str(&raw).unwrap();
        assert_eq!(reply["op"], "error");
        assert!(reply["error"].as_str().unwrap().contains("503"));
    }

    #[test]
    fn save_persists_source_and_init_returns_it() {
        let host = MockHost::install().with_capabilities(&["storage"]);
        let mut plugin = PlantUmlPreview;
        let save = json!({ "op": "save", "source": "@startuml\nAlice -> Bob\n@enduml" });
        plugin
            .handle(
                VIEW,
                ViewEvent::Message(save.to_string()),
                &host.invocation(),
            )
            .unwrap();
        assert_eq!(host.view_messages().pop().unwrap().1, "{\"op\":\"saved\"}");
        let init = json!({ "op": "init" });
        plugin
            .handle(
                VIEW,
                ViewEvent::Message(init.to_string()),
                &host.invocation(),
            )
            .unwrap();
        let reply: Value = serde_json::from_str(&host.view_messages().pop().unwrap().1).unwrap();
        assert_eq!(reply["op"], "state");
        assert_eq!(reply["source"], "@startuml\nAlice -> Bob\n@enduml");
    }

    #[test]
    fn copy_routes_through_host_clipboard() {
        let host = MockHost::install().with_capabilities(&["clipboard"]);
        let mut plugin = PlantUmlPreview;
        let message = json!({ "op": "copy", "text": svg_sample() });
        plugin
            .handle(
                VIEW,
                ViewEvent::Message(message.to_string()),
                &host.invocation(),
            )
            .unwrap();
        assert_eq!(host.clipboard().as_deref(), Some(svg_sample()));
        let reply: Value = serde_json::from_str(&host.view_messages().pop().unwrap().1).unwrap();
        assert_eq!(reply["op"], "copied");
    }

    #[test]
    fn copy_rejects_oversized_content_without_echoing_it() {
        let host = MockHost::install().with_capabilities(&["clipboard"]);
        let mut plugin = PlantUmlPreview;
        let secret = "secret-marker";
        let huge = format!("{}{}", secret, "x".repeat(MAX_SVG_BYTES));
        let message = json!({ "op": "copy", "text": huge });
        plugin
            .handle(
                VIEW,
                ViewEvent::Message(message.to_string()),
                &host.invocation(),
            )
            .unwrap();
        assert!(host.clipboard().is_none());
        let raw = host.view_messages().pop().unwrap().1;
        assert!(!raw.contains(secret));
        let reply: Value = serde_json::from_str(&raw).unwrap();
        assert_eq!(reply["op"], "error");
    }

    #[test]
    fn render_rejects_non_svg_response() {
        let host = MockHost::install().with_capabilities(&["storage", "net:www.plantuml.com"]);
        host.on_fetch(|_| {
            Ok(HttpResponse {
                status: 200,
                headers: vec![],
                body: b"not svg".to_vec(),
            })
        });
        let mut plugin = PlantUmlPreview;
        let message = json!({ "op": "render", "source": "Alice -> Bob" });
        plugin
            .handle(
                VIEW,
                ViewEvent::Message(message.to_string()),
                &host.invocation(),
            )
            .unwrap();
        let reply: Value = serde_json::from_str(&host.view_messages().pop().unwrap().1).unwrap();
        assert_eq!(reply["op"], "error");
        assert!(reply["error"].as_str().unwrap().contains("SVG"));
    }
}
