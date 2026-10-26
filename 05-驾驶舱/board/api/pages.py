# -*- coding: utf-8 -*-
"""服务端渲染的登录壳页与权限自检页。

第 1 期用自检页承载验收：登录后能看到自己的角色与 8 个权限位的实际取值。
第 2 期起 ``/`` 改为注入数据的 V6 看板，自检页移到 ``/whoami``。
"""
from __future__ import annotations

import json
from html import escape


def _json_for_script(value) -> str:
    """把服务端数据安全嵌入 <script>，避免文本提前闭合标签。"""
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c").replace(">", "\\u003e")


AUTH_PAGE = """<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title>项目管理驾驶舱 - 钉钉登录</title>
  <style>
    :root { color-scheme: light; font-family: "Microsoft YaHei UI", "Microsoft YaHei", sans-serif; }
    * { box-sizing: border-box; }
    body { margin: 0; min-height: 100vh; display: grid; place-items: center; background: #eef7ff; color: #102544; }
    main { width: min(440px, calc(100vw - 32px)); padding: 34px 30px; border: 1px solid #d9e6f4; border-radius: 16px; background: #fff; box-shadow: 0 16px 40px rgba(38,89,145,.1); text-align: center; }
    .mark { display: grid; place-items: center; width: 44px; height: 44px; margin: 0 auto 16px; border-radius: 12px; background: #2f6fed; color: #fff; font-weight: 800; }
    h1 { margin: 0; font-size: 21px; }
    p { margin: 10px 0 0; color: #6680a3; line-height: 1.7; font-size: 13px; }
    button { margin-top: 22px; padding: 10px 18px; border: 0; border-radius: 9px; background: #1677ff; color: #fff; font: inherit; cursor: pointer; }
    button:disabled { cursor: not-allowed; opacity: .55; }
    a { display: inline-block; margin-top: 14px; color: #1768c8; font-size: 12px; text-decoration: none; }
    a:hover { text-decoration: underline; }
    #auth-status { min-height: 22px; margin-top: 14px; color: #b33b45; font-size: 12px; }
    .hint { margin-top: 18px; padding-top: 14px; border-top: 1px solid #edf2f8; color: #8494a8; font-size: 11px; }
  </style>
</head>
<body>
  <main data-page="board-auth">
    <div class="mark" aria-hidden="true">PM</div>
    <h1>项目管理驾驶舱</h1>
    <p>请从钉钉工作台打开本应用；普通浏览器可使用钉钉账号登录。</p>
    <button id="dingtalk-login" type="button">钉钉免登</button>
    <a href="/auth/dingtalk/start">普通浏览器使用钉钉登录</a>
    <div id="auth-status" role="status" aria-live="polite"></div>
    <div class="hint">页面只向已获得驾驶舱授权的人员开放。</div>
  </main>
  <script src="https://g.alicdn.com/dingding/dingtalk-jsapi/2.15.1/dingtalk.open.js"></script>
  <script>
    var authConfig = __AUTH_CONFIG__;
    var button = document.getElementById('dingtalk-login');
    var statusBox = document.getElementById('auth-status');
    function setStatus(message) { statusBox.textContent = message || ''; }
    function fail(message) { button.disabled = false; setStatus(message || '钉钉免登失败，请重试。'); }
    function complete(result) {
      var code = result && (result.code || result.authCode);
      if (!code) { fail('未获取到钉钉授权码，请从钉钉工作台重新打开。'); return; }
      button.disabled = true;
      setStatus('正在验证当前人员权限…');
      fetch('/auth/dingtalk/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'same-origin',
        body: JSON.stringify({ authCode: code })
      }).then(function (response) {
        if (response.ok) { window.location.replace('/'); return null; }
        return response.json().catch(function () { return {}; }).then(function (payload) {
          throw new Error(payload.detail || '当前人员没有驾驶舱访问权限。');
        });
      }).catch(function (error) { fail(error.message); });
    }
    function invokeRequestCode(dingtalk) {
      var legacy = dingtalk.runtime && dingtalk.runtime.permission && dingtalk.runtime.permission.requestAuthCode;
      var modern = dingtalk.requestAuthCode;
      var api = legacy || modern;
      if (!api) { fail('当前钉钉版本不支持免登，请升级钉钉后重试。'); return; }
      button.disabled = true;
      setStatus('正在获取钉钉身份…');
      var options = {
        clientId: authConfig.clientId,
        corpId: authConfig.corpId,
        onSuccess: complete,
        success: complete,
        onFail: fail,
        fail: fail
      };
      try { api.call(legacy ? dingtalk.runtime.permission : dingtalk, options); }
      catch (error) { fail(error.message); }
    }
    function requestCode() {
      if (!authConfig.clientId || !authConfig.corpId) { fail('服务端尚未配置钉钉 Client ID 或 CorpId。'); return; }
      var dingtalk = window.dd;
      if (!dingtalk) { window.location.assign('/auth/dingtalk/start'); return; }
      if (typeof dingtalk.ready === 'function') dingtalk.ready(function () { invokeRequestCode(dingtalk); });
      else invokeRequestCode(dingtalk);
    }
    button.addEventListener('click', requestCode);
    if (window.dd) requestCode();
  </script>
</body>
</html>"""


def render_auth_page(client_id: str, corp_id: str) -> str:
    """无数据的登录壳页，只负责取到 authCode。"""
    return AUTH_PAGE.replace(
        "__AUTH_CONFIG__",
        _json_for_script({"clientId": str(client_id or ""), "corpId": str(corp_id or "")}),
    )


def render_denied_page(display_name: str = "") -> str:
    """无权限提示，不含任何业务数据。"""
    name = escape(str(display_name or "").strip())
    greeting = f"当前人员：{name}。" if name else ""
    return (
        '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        "<title>无驾驶舱访问权限</title><style>"
        'body{margin:0;min-height:100vh;display:grid;place-items:center;background:#eef7ff;color:#102544;'
        'font-family:"Microsoft YaHei UI","Microsoft YaHei",sans-serif}'
        "main{width:min(440px,calc(100vw - 32px));padding:32px;border:1px solid #f0d3d6;border-radius:16px;"
        "background:#fff;text-align:center;box-shadow:0 16px 40px rgba(145,38,50,.08)}"
        "h1{margin:0;font-size:21px}p{margin:12px 0 0;color:#6680a3;line-height:1.7;font-size:13px}"
        '</style></head><body><main data-page="board-denied"><h1>暂无驾驶舱访问权限</h1>'
        f"<p>{greeting}请联系 Admin 在驾驶舱「权限管理」中添加授权。</p>"
        "</main></body></html>"
    )


WHOAMI_PAGE = """<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title>驾驶舱权限自检</title>
  <style>
    :root { color-scheme: light; font-family: "Microsoft YaHei UI", "Microsoft YaHei", sans-serif; }
    * { box-sizing: border-box; }
    body { margin: 0; padding: 24px 16px 48px; background: #f4f7fb; color: #172033; }
    main { max-width: 760px; margin: 0 auto; }
    h1 { margin: 0 0 6px; font-size: 22px; }
    .sub { margin: 0 0 22px; color: #65748b; font-size: 13px; }
    .card { padding: 20px; border: 1px solid #e0e7f0; border-radius: 14px; background: #fff; box-shadow: 0 8px 22px rgba(34,58,92,.05); margin-bottom: 16px; }
    .card h2 { margin: 0 0 14px; font-size: 15px; color: #28476f; }
    table { width: 100%; border-collapse: collapse; font-size: 13px; }
    th, td { padding: 8px 10px; border-bottom: 1px solid #eef2f7; text-align: left; }
    th { width: 168px; color: #65748b; font-weight: 600; }
    td code { color: #28476f; }
    .perm { display: flex; align-items: center; justify-content: space-between; padding: 9px 12px; border-bottom: 1px solid #eef2f7; font-size: 13px; }
    .perm:last-child { border-bottom: 0; }
    .on { color: #1b6b3a; font-weight: 600; }
    .off { color: #9aa7b8; }
    .muted { color: #9aa7b8; }
    a.logout { display: inline-block; margin-top: 8px; color: #1768c8; font-size: 12px; }
    @media (max-width: 480px) { th { width: 116px; } }
  </style>
</head>
<body>
  <main data-page="board-whoami">
    <h1>驾驶舱权限自检</h1>
    <p class="sub">本页显示服务端按当前 MySQL 授权判定出的结果。看板在 <a href="/">首页</a>。</p>
    <div class="card">
      <h2>身份</h2>
      <table id="identity"></table>
    </div>
    <div class="card">
      <h2>权限位</h2>
      <div id="permissions"></div>
    </div>
    <div class="card"><h2>可见业务页面</h2><div id="pages"></div></div>
    <a class="logout" href="#" id="logout">退出登录</a>
  </main>
  <script>
    var BOOTSTRAP = __BOOTSTRAP__;
    function esc(value) {
      return String(value == null ? '' : value).replace(/[&<>"]/g, function (c) {
        return ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c];
      });
    }
    function cell(value) {
      return value === null || value === undefined || value === ''
        ? '<span class="muted">—</span>'
        : '<code>' + esc(value) + '</code>';
    }
    var rows = [
      ['钉钉 userId', BOOTSTRAP.userId],
      ['姓名', BOOTSTRAP.displayName],
      ['授权角色', BOOTSTRAP.configuredRole],
      ['看板角色', BOOTSTRAP.role],
      ['可见范围', BOOTSTRAP.scope],
      ['本科室', BOOTSTRAP.dept],
      ['本人', BOOTSTRAP.person],
      ['通讯录查询', BOOTSTRAP.directoryStatus]
    ];
    document.getElementById('identity').innerHTML = rows.map(function (r) {
      return '<tr><th>' + esc(r[0]) + '</th><td>' + cell(r[1]) + '</td></tr>';
    }).join('');
    document.getElementById('permissions').innerHTML = BOOTSTRAP.allPermissions.map(function (name) {
      var granted = BOOTSTRAP.permissions.indexOf(name) >= 0;
      return '<div class="perm"><span>' + esc(name) + '</span><span class="' + (granted ? 'on' : 'off') + '">' +
        (granted ? '✓ 有' : '— 无') + '</span></div>';
    }).join('');
    var pageLabels = {overview:'项目总览',progress:'项目进度',cost:'成本分析',staff:'人员效率',
      issues:'问题闭环',risk:'风险预警',km:'关键指标',it:'IT项目（总览、工程）',engineering:'工程部',data:'数据中心',log:'系统日志'};
    document.getElementById('pages').innerHTML = BOOTSTRAP.allPages.map(function (key) {
      var granted = BOOTSTRAP.allowedPages.indexOf(key) >= 0;
      return '<div class="perm"><span>' + esc(pageLabels[key] || key) + '</span><span class="' +
        (granted ? 'on' : 'off') + '">' + (granted ? '✓ 可见' : '— 不可见') + '</span></div>';
    }).join('');
    document.getElementById('logout').addEventListener('click', function (event) {
      event.preventDefault();
      fetch('/auth/logout', { method: 'POST', credentials: 'same-origin' })
        .then(function () { window.location.replace('/'); });
    });
  </script>
</body>
</html>"""


def render_whoami_page(bootstrap: dict) -> str:
    """权限自检页：把 /api/bootstrap 的判定结果直接摊开显示。"""
    return WHOAMI_PAGE.replace("__BOOTSTRAP__", _json_for_script(bootstrap))
