"""Server-rendered interactive R&D pipeline dashboard."""
from __future__ import annotations

import json
from html import escape
from pathlib import Path

from pipeline.payload import _json_value, build_pipeline_payload


TEMPLATE_PATH = Path(__file__).with_name("templates") / "pipeline.html"
STATIC_PATH = Path(__file__).with_name("static")
PIPELINE_STATIC_FILES = {
    "pipeline.css": "text/css",
    "pipeline-common.js": "text/javascript",
    "pipeline-ai.js": "text/javascript",
    "pipeline-dashboard.js": "text/javascript",
}


def render_pipeline_page(snapshot, served_at, principal=None):
    """Render the dashboard without allowing source text to close its script tag."""
    display_payload = build_pipeline_payload(snapshot, served_at)
    if principal is not None:
        display_payload["viewer"] = {
            "userId": principal.user_id,
            "displayName": principal.display_name,
        }
    payload = json.dumps(
        display_payload,
        ensure_ascii=False,
        separators=(",", ":"),
        # Keep the page available during mixed-version deployments where a
        # newly added snapshot column may still contain a Decimal/date value.
        default=_json_value,
    )
    payload = payload.replace("<", "\\u003c").replace(">", "\\u003e")
    template = TEMPLATE_PATH.read_text(encoding="utf-8")
    return template.replace("__PIPELINE_PAYLOAD__", payload)


def read_pipeline_static(name):
    """Return one whitelisted dashboard asset with its media type, or None."""
    media_type = PIPELINE_STATIC_FILES.get(name)
    if media_type is None:
        return None
    return (STATIC_PATH / name).read_text(encoding="utf-8"), media_type


def render_pipeline_auth_page(client_id, corp_id):
    """Render a data-free shell that obtains a DingTalk H5 auth code."""
    auth_config = json.dumps(
        {"clientId": str(client_id or ""), "corpId": str(corp_id or "")},
        ensure_ascii=False,
        separators=(",", ":"),
    ).replace("<", "\\u003c").replace(">", "\\u003e")
    return f'''<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title>研发管线项目管理驾驶舱 - 钉钉登录</title>
  <style>
    :root {{ color-scheme: light; font-family: "Microsoft YaHei UI", "Microsoft YaHei", sans-serif; }}
    * {{ box-sizing: border-box; }}
    body {{ margin: 0; min-height: 100vh; display: grid; place-items: center; background: #eef7ff; color: #102544; }}
    main {{ width: min(440px, calc(100vw - 32px)); padding: 34px 30px; border: 1px solid #d9e6f4; border-radius: 16px; background: #fff; box-shadow: 0 16px 40px rgba(38,89,145,.1); text-align: center; }}
    .mark {{ display: grid; place-items: center; width: 44px; height: 44px; margin: 0 auto 16px; border-radius: 12px; background: #2f6fed; color: #fff; font-weight: 800; }}
    h1 {{ margin: 0; font-size: 21px; }}
    p {{ margin: 10px 0 0; color: #6680a3; line-height: 1.7; font-size: 13px; }}
    button {{ margin-top: 22px; padding: 10px 18px; border: 0; border-radius: 9px; background: #1677ff; color: #fff; font: inherit; cursor: pointer; }}
    button:disabled {{ cursor: not-allowed; opacity: .55; }}
    a {{ display: inline-block; margin-top: 14px; color: #1768c8; font-size: 12px; text-decoration: none; }}
    a:hover {{ text-decoration: underline; }}
    #auth-status {{ min-height: 22px; margin-top: 14px; color: #b33b45; font-size: 12px; }}
    .hint {{ margin-top: 18px; padding-top: 14px; border-top: 1px solid #edf2f8; color: #8494a8; font-size: 11px; }}
  </style>
</head>
<body>
  <main data-page="pipeline-auth">
    <div class="mark" aria-hidden="true">PM</div>
    <h1>研发管线项目管理驾驶舱</h1>
    <p>请从钉钉工作台打开本应用；普通浏览器可使用钉钉账号登录。</p>
    <button id="dingtalk-login" type="button">钉钉免登</button>
    <a href="/auth/dingtalk/start">普通浏览器使用钉钉登录</a>
    <div id="auth-status" role="status" aria-live="polite"></div>
    <div class="hint">页面只向已在“后台推送人ID”表单配置 <code>dashboard</code> 类型的人员开放。</div>
  </main>
  <script src="https://g.alicdn.com/dingding/dingtalk-jsapi/2.15.1/dingtalk.open.js"></script>
  <script>
    const authConfig = {auth_config};
    const button = document.getElementById('dingtalk-login');
    const status = document.getElementById('auth-status');
    const setStatus = (message) => {{ status.textContent = message || ''; }};
    const fail = (message) => {{ button.disabled = false; setStatus(message || '钉钉免登失败，请重试。'); }};
    const complete = async (result) => {{
      const code = result && (result.code || result.authCode);
      if (!code) {{ fail('未获取到钉钉授权码，请从钉钉工作台重新打开。'); return; }}
      button.disabled = true;
      setStatus('正在验证当前人员权限…');
      try {{
        const response = await fetch('/auth/dingtalk/login', {{
          method: 'POST',
          headers: {{ 'Content-Type': 'application/json' }},
          credentials: 'same-origin',
          body: JSON.stringify({{ authCode: code }})
        }});
        if (!response.ok) {{
          const payload = await response.json().catch(() => ({{}}));
          throw new Error(payload.detail || '当前人员没有驾驶舱访问权限。');
        }}
        window.location.replace('/pipeline');
      }} catch (error) {{ fail(error.message); }}
    }};
    const invokeRequestCode = (dingtalk) => {{
      const legacy = dingtalk.runtime && dingtalk.runtime.permission && dingtalk.runtime.permission.requestAuthCode;
      const modern = dingtalk.requestAuthCode;
      const api = legacy || modern;
      if (!api) {{ fail('当前钉钉版本不支持免登，请升级钉钉后重试。'); return; }}
      button.disabled = true;
      setStatus('正在获取钉钉身份…');
      const options = {{
        clientId: authConfig.clientId,
        corpId: authConfig.corpId,
        onSuccess: complete,
        success: complete,
        onFail: fail,
        fail: fail
      }};
      try {{ api.call(legacy ? dingtalk.runtime.permission : dingtalk, options); }}
      catch (error) {{ fail(error.message); }}
    }};
    const requestCode = () => {{
      if (!authConfig.clientId || !authConfig.corpId) {{ fail('服务端尚未配置钉钉 Client ID 或 CorpId。'); return; }}
      const dingtalk = window.dd;
      if (!dingtalk) {{ window.location.assign('/auth/dingtalk/start'); return; }}
      if (typeof dingtalk.ready === 'function') dingtalk.ready(() => invokeRequestCode(dingtalk));
      else invokeRequestCode(dingtalk);
    }};
    button.addEventListener('click', requestCode);
    if (window.dd) requestCode();
  </script>
</body>
</html>'''


def render_pipeline_denied_page(display_name=""):
    """Render a safe permission-denied response without snapshot data."""
    name = escape(str(display_name or "").strip())
    greeting = f"当前人员：{name}。" if name else ""
    return f'''<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>无驾驶舱访问权限</title><style>
body{{margin:0;min-height:100vh;display:grid;place-items:center;background:#eef7ff;color:#102544;font-family:"Microsoft YaHei UI","Microsoft YaHei",sans-serif}}
main{{width:min(440px,calc(100vw - 32px));padding:32px;border:1px solid #f0d3d6;border-radius:16px;background:#fff;text-align:center;box-shadow:0 16px 40px rgba(145,38,50,.08)}}
h1{{margin:0;font-size:21px}}p{{margin:12px 0 0;color:#6680a3;line-height:1.7;font-size:13px}}
</style></head><body><main data-page="pipeline-denied"><h1>暂无驾驶舱访问权限</h1><p>{greeting}请联系管理员在“后台推送人ID”表单中添加类型为 <code>dashboard</code> 的授权记录。</p></main></body></html>'''
